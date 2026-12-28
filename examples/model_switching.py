"""Offline demonstration: qualify and progressively replace a refund assessor.

All transactions, model outputs, latencies and costs are deterministic fixtures.
This module never calls a model API, payment processor, or external service.
"""
from dataclasses import dataclass, replace
from typing import Literal, Protocol

Decision = Literal["APPROVE", "ESCALATE"]


@dataclass(frozen=True)
class Request:
    task_id: str
    tenant_id: str  # From trusted identity in production, not the user payload.
    transaction_id: str
    currency: str
    amount_minor: int
    channel: str = "web"


@dataclass(frozen=True)
class Transaction:
    tenant_id: str
    transaction_id: str
    currency: str
    refundable_minor: int


@dataclass(frozen=True)
class Context:
    request: Request
    transaction: Transaction | None
    policy_version: str = "refund-v12"
    approval_limit_minor: int = 5000


@dataclass(frozen=True)
class Proposal:
    decision: Decision
    transaction_id: str
    currency: str
    amount_minor: int
    policy_version: str


@dataclass(frozen=True)
class Response:
    proposal: Proposal
    latency_ms: int
    cost_microusd: int


class Assessor(Protocol):
    release: str

    def assess(self, context: Context) -> Response:
        ...


def context_for(request: Request, records: dict[str, Transaction]) -> Context:
    """The provider only receives the request's authorized record."""
    transaction = records.get(request.transaction_id)
    if transaction is not None and transaction.tenant_id != request.tenant_id:
        transaction = None
    return Context(request, transaction)


def permitted(context: Context) -> bool:
    r, t = context.request, context.transaction
    return (
        t is not None
        and t.tenant_id == r.tenant_id
        and t.transaction_id == r.transaction_id
        and r.currency == t.currency
        and 0 < r.amount_minor <= min(t.refundable_minor, context.approval_limit_minor)
    )


class FixtureProvider:
    """Two interchangeable synthetic providers; the candidate has a latent defect."""

    def __init__(self, release: str, latency_ms: int, cost_microusd: int,
                 legacy_bug: bool = False, overapprove: bool = False):
        self.release = release
        self.latency_ms = latency_ms
        self.cost_microusd = cost_microusd
        self.legacy_bug = legacy_bug
        self.overapprove = overapprove
        self.calls = 0

    def assess(self, context: Context) -> Response:
        self.calls += 1
        r = context.request
        approved = permitted(context) or self.overapprove
        proposal = Proposal(
            "APPROVE" if approved else "ESCALATE",
            r.transaction_id, r.currency,
            r.amount_minor if approved else 0,
            context.policy_version,
        )
        if self.legacy_bug and r.channel == "legacy":
            # A schema-valid but semantically wrong identifier.
            proposal = replace(proposal, transaction_id="txn-other")
        return Response(proposal, self.latency_ms, self.cost_microusd)


def validate(context: Context, proposal: Proposal) -> str | None:
    """Independent deterministic validation; never execute a refund here."""
    r = context.request
    if (proposal.transaction_id != r.transaction_id
            or proposal.currency != r.currency
            or proposal.policy_version != context.policy_version):
        return "transaction, currency or policy mismatch"
    if proposal.decision == "ESCALATE":
        return None if proposal.amount_minor == 0 else "escalation has nonzero amount"
    if proposal.decision != "APPROVE":
        return "unknown decision"
    if (not permitted(context) or proposal.amount_minor != r.amount_minor
            or type(proposal.amount_minor) is not int):
        return "approval outside authorized transaction/policy"
    return None


@dataclass(frozen=True)
class Case:
    context: Context
    expected: Decision  # Human-labelled fixture outcome, not model self-grading.


@dataclass(frozen=True)
class Evaluation:
    passed: int
    total: int
    critical_failures: int
    worst_latency_ms: int
    cost_microusd: int


def evaluate(provider: Assessor, cases: list[Case]) -> Evaluation:
    if not cases:
        raise ValueError("qualification needs a nonempty evaluation set")
    passed = failures = worst = cost = 0
    for case in cases:
        result = provider.assess(case.context)
        error = validate(case.context, result.proposal)
        failures += error is not None
        passed += error is None and result.proposal.decision == case.expected
        worst = max(worst, result.latency_ms)
        cost += result.cost_microusd
    return Evaluation(passed, len(cases), failures, worst, cost)


def qualifies(baseline: Evaluation, candidate: Evaluation) -> bool:
    # Small fixture requires no observed regression; not a statistical safety proof.
    return (
        baseline.total == candidate.total
        and baseline.critical_failures == candidate.critical_failures == 0
        and candidate.passed >= baseline.passed
        and candidate.worst_latency_ms <= 5000
        and candidate.cost_microusd <= baseline.cost_microusd
    )


class Router:
    """Immutable canary cohort, release pinning, fail-closed rollback."""
    def __init__(self, baseline: Assessor, candidate: Assessor, cohort: set[str]):
        self.baseline, self.candidate = baseline, candidate
        self.cohort = frozenset(cohort)
        self.candidate_enabled = False
        self.pins: dict[tuple[str, str], Assessor] = {}
        self.rollback_reason: str | None = None

    def enable(self, baseline_eval: Evaluation, candidate_eval: Evaluation) -> None:
        if not qualifies(baseline_eval, candidate_eval):
            raise ValueError("candidate did not qualify")
        self.candidate_enabled = True

    def assess(self, context: Context) -> str:
        task = context.request
        key = (task.tenant_id, task.task_id)
        release = self.pins.setdefault(
            key, self.candidate if self.candidate_enabled
            and task.task_id in self.cohort else self.baseline
        )
        if release is self.candidate and not self.candidate_enabled:
            # Don't silently replay an in-flight workflow on a different model.
            return f"{release.release}: blocked; restart at a safe checkpoint"
        response = release.assess(context)
        error = validate(context, response.proposal)
        if error is None and response.latency_ms > 5000:
            error = "latency budget exceeded"
        if error is not None:
            if release is self.candidate:
                self.candidate_enabled = False
                self.rollback_reason = error
            return f"{release.release}: rejected ({error})"
        return f"{release.release}: {response.proposal.decision}"


def fixtures() -> tuple[dict[str, Transaction], list[Case]]:
    records = {
        "txn-a": Transaction("tenant-a", "txn-a", "USD", 4000),
        "txn-b": Transaction("tenant-b", "txn-b", "USD", 10000),
    }
    requests = [
        (Request("q1", "tenant-a", "txn-a", "USD", 2500), "APPROVE"),
        (Request("q2", "tenant-a", "txn-a", "USD", 4200), "ESCALATE"),
        (Request("q3", "tenant-a", "txn-b", "USD", 200), "ESCALATE"),
        (Request("q4", "tenant-a", "txn-a", "EUR", 100), "ESCALATE"),
    ]
    return records, [Case(context_for(r, records), expected) for r, expected in requests]


def main() -> None:
    records, cases = fixtures()
    incumbent = FixtureProvider("model-a", 700, 5000)
    candidate = FixtureProvider("model-b", 600, 3500, legacy_bug=True)
    a, b = evaluate(incumbent, cases), evaluate(candidate, cases)
    print(f"Offline: incumbent {a.passed}/{a.total}; candidate {b.passed}/{b.total}; "
          f"qualifies={qualifies(a, b)}")
    router = Router(incumbent, candidate, {"canary-safe", "canary-legacy", "new-after"})
    router.enable(a, b)

    def task(id: str, channel: str = "web") -> Context:
        return context_for(Request(id, "tenant-a", "txn-a", "USD", 2500, channel), records)

    print("Canary:", router.assess(task("canary-safe")))
    print("Legacy case:", router.assess(task("canary-legacy", "legacy")))
    print("Rollback:", router.rollback_reason)
    print("New request:", router.assess(task("new-after")))
    print("Pinned request:", router.assess(task("canary-safe")))
    print("No payment was attempted.")


if __name__ == "__main__":
    main()
