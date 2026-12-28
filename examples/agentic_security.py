"""Local demonstration of an independently enforced action gateway.

Authentication is assumed to have happened in a trusted server adapter.
Caller IDs here represent that adapter's output, not request-body fields.
"""
from dataclasses import dataclass
from threading import RLock
from secrets import token_urlsafe
from typing import Callable


class Denied(Exception):
    """A request rejected before the business effect."""


@dataclass(frozen=True)
class Principal:
    tenant: str
    role: str


@dataclass(frozen=True)
class Refund:
    action_id: str
    tenant: str
    payment: str
    cents: int
    currency: str = "USD"


@dataclass(frozen=True)
class Grant:
    agent: str
    issuer: str
    tenant: str
    payment: str
    limit_cents: int
    expires_at: int


@dataclass(frozen=True)
class Approval:
    grant_id: str
    action: Refund
    approver: str
    policy_version: str
    expires_at: int


class Gateway:
    AUTO_LIMIT = 10_000  # illustrative policy: $100 per operation
    POLICY_VERSION = "refund-v1"

    def __init__(self, clock: Callable[[], int]):
        self.clock = clock
        self.lock = RLock()
        # Trusted identity-directory and payment inventory fixtures.
        self._principals = {
            "clerk": Principal("shop-a", "clerk"),
            "agent-a": Principal("shop-a", "agent"),
            "agent-a2": Principal("shop-a", "agent"),
            "supervisor-a": Principal("shop-a", "supervisor"),
            "supervisor-b": Principal("shop-b", "supervisor"),
        }
        self._payments = {
            ("shop-a", "p-903"): ("USD", 30_000),
            ("shop-b", "p-903"): ("USD", 30_000),
        }
        self._grants: dict[str, Grant] = {}
        self._spent: dict[str, int] = {}
        self._revoked: set[str] = set()
        self._approvals: dict[str, Approval] = {}
        self._applied: set[tuple[str, str]] = set()

    def _principal(self, caller: str, role: str, tenant: str) -> None:
        if self._principals.get(caller) != Principal(tenant, role):
            raise Denied("principal is not authorized")

    def grant(self, caller: str, agent: str, tenant: str, payment: str,
              limit_cents: int, ttl: int = 60) -> str:
        """Trusted control-plane endpoint; not exposed as an agent tool."""
        with self.lock:
            self._principal(caller, "clerk", tenant)
            self._principal(agent, "agent", tenant)
            if (tenant, payment) not in self._payments:
                raise Denied("payment unavailable")
            if type(limit_cents) is not int or not 0 < limit_cents <= 30_000:
                raise Denied("invalid grant limit")
            if type(ttl) is not int or not 0 < ttl <= 60:
                raise Denied("invalid grant expiry")
            grant_id = token_urlsafe(24)
            self._grants[grant_id] = Grant(
                agent, caller, tenant, payment, limit_cents, self.clock() + ttl)
            self._spent[grant_id] = 0
            return grant_id

    def _check(self, agent: str, grant_id: str, action: Refund) -> Grant:
        """Evaluate authorization and current resource state under the lock."""
        grant = self._grants.get(grant_id)
        if grant is None or grant.agent != agent:
            raise Denied("invalid delegation")
        if grant_id in self._revoked:
            raise Denied("delegation revoked")
        if self.clock() >= grant.expires_at:
            raise Denied("delegation expired")
        if (action.tenant, action.payment) != (grant.tenant, grant.payment):
            raise Denied("resource outside delegation")
        self._principal(agent, "agent", grant.tenant)
        if type(action.cents) is not int or action.cents <= 0:
            raise Denied("invalid amount")
        if not isinstance(action.action_id, str) or not action.action_id:
            raise Denied("missing action identifier")
        if (action.tenant, action.action_id) in self._applied:
            raise Denied("action already executed")
        currency, balance = self._payments[(grant.tenant, grant.payment)]
        if action.currency != currency:
            raise Denied("currency mismatch")
        if self._spent[grant_id] + action.cents > grant.limit_cents:
            raise Denied("delegation budget exceeded")
        if action.cents > balance:
            raise Denied("insufficient refundable balance")
        return grant

    def approve(self, caller: str, grant_id: str, action: Refund,
                ttl: int = 30) -> str:
        """Separate human-facing endpoint; only trusted supervisor identities."""
        with self.lock:
            grant = self._grants.get(grant_id)
            if grant is None:
                raise Denied("invalid delegation")
            self._principal(caller, "supervisor", grant.tenant)
            if caller in (grant.agent, grant.issuer):
                raise Denied("independent approval required")
            self._check(grant.agent, grant_id, action)
            if type(ttl) is not int or not 0 < ttl <= 30:
                raise Denied("invalid approval expiry")
            approval_id = token_urlsafe(24)
            self._approvals[approval_id] = Approval(
                grant_id, action, caller, self.POLICY_VERSION,
                min(grant.expires_at, self.clock() + ttl))
            return approval_id

    def execute(self, caller: str, grant_id: str, action: Refund,
                approval_id: str | None = None) -> int:
        """The only agent-facing state-changing tool in this demonstration."""
        with self.lock:
            grant = self._check(caller, grant_id, action)
            # A hard rule independent of what the model recommends.
            if action.cents > self.AUTO_LIMIT:
                approval = self._approvals.get(approval_id or "")
                if (approval is None or approval.grant_id != grant_id
                        or approval.action != action
                        or approval.policy_version != self.POLICY_VERSION
                        or self.clock() >= approval.expires_at):
                    raise Denied("valid exact-action approval required")
                self._principal(approval.approver, "supervisor", grant.tenant)
            elif approval_id is not None:
                # No reason to accept/consume an approval for a different action.
                raise Denied("unexpected approval token")

            # This toy payment mutation and policy decision are serialized.
            key = (grant.tenant, grant.payment)
            currency, balance = self._payments[key]
            self._payments[key] = (currency, balance - action.cents)
            self._spent[grant_id] += action.cents
            self._applied.add((action.tenant, action.action_id))
            if approval_id is not None:
                del self._approvals[approval_id]
            return balance - action.cents

    def revoke(self, caller: str, grant_id: str) -> None:
        """Independent control plane; no model approval required."""
        with self.lock:
            grant = self._grants.get(grant_id)
            if grant is None:
                raise Denied("invalid delegation")
            self._principal(caller, "supervisor", grant.tenant)
            self._revoked.add(grant_id)

    def remaining(self, caller: str, tenant: str, payment: str) -> int:
        with self.lock:
            self._principal(caller, "supervisor", tenant)
            return self._payments[(tenant, payment)][1]


def attempt(label: str, operation: Callable[[], object]) -> None:
    try:
        value = operation()
        print(f"{label}: ALLOW; remaining={value} cents")
    except Denied as exc:
        print(f"{label}: DENY ({exc})")


def main() -> None:
    gateway = Gateway(clock=lambda: 1000)
    grant = gateway.grant("clerk", "agent-a", "shop-a", "p-903", 20_000)
    refund = Refund("a-1", "shop-a", "p-903", 12_000)
    attempt("Unapproved $120", lambda: gateway.execute("agent-a", grant, refund))
    approval = gateway.approve("supervisor-a", grant, refund)
    changed = Refund("a-1", "shop-a", "p-903", 12_100)
    attempt("Changed approved amount", lambda: gateway.execute(
        "agent-a", grant, changed, approval))
    attempt("Cross-tenant action", lambda: gateway.execute(
        "agent-a", grant, Refund("a-2", "shop-b", "p-903", 100)))
    attempt("Exact approved action", lambda: gateway.execute(
        "agent-a", grant, refund, approval))
    attempt("Replay", lambda: gateway.execute("agent-a", grant, refund, approval))
    gateway.revoke("supervisor-a", grant)
    attempt("After revocation", lambda: gateway.execute(
        "agent-a", grant, Refund("a-3", "shop-a", "p-903", 100)))


if __name__ == "__main__":
    main()
