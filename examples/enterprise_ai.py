"""Intelligence as a Service: local, tenant-scoped contract assessment.

All identities, documents, token counts, prices and elapsed times are synthetic.
No external models, credentials, cloud resources, or real payments are used.
"""
from dataclasses import dataclass, replace
from collections import Counter
from typing import Literal, Protocol

Outcome = Literal["ANSWERED", "ABSTAIN", "DENIED", "BUDGET", "SLA_MISS"]


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant: str
    capabilities: frozenset[str]


@dataclass(frozen=True)
class Request:
    product: str
    max_cost_microusd: int = 6000
    max_latency_ms: int = 1000


@dataclass(frozen=True)
class Document:
    document_id: str
    tenant: str
    product: str
    discount_bps: int
    current: bool
    readers: frozenset[str]


@dataclass(frozen=True)
class Evidence:
    document_id: str
    product: str
    discount_bps: int


@dataclass(frozen=True)
class ModelResult:
    discount_bps: int
    evidence_id: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_microusd: int


@dataclass(frozen=True)
class Result:
    status: Outcome
    discount_bps: int | None = None
    evidence_id: str | None = None
    reason: str = ""
    latency_ms: int = 0
    cost_microusd: int = 0


class QuoteModel(Protocol):
    maximum_cost_microusd: int

    def propose(self, product: str, evidence: tuple[Evidence, ...]) -> ModelResult:
        ...


class FixtureModel:
    """Replaceable local provider with configurable faults."""
    maximum_cost_microusd = 6000

    def __init__(self, fault: str | None = None, cost_microusd: int = 4500):
        self.fault = fault
        self.cost_microusd = cost_microusd
        self.calls = 0

    def propose(self, product: str, evidence: tuple[Evidence, ...]) -> ModelResult:
        self.calls += 1
        e = evidence[0]
        result = ModelResult(e.discount_bps, e.document_id, 120, 18, 80,
                             self.cost_microusd)
        if self.fault == "wrong-value":
            return replace(result, discount_bps=e.discount_bps + 100)
        if self.fault == "wrong-evidence":
            return replace(result, evidence_id="contract-tenant-b")
        if self.fault == "slow":
            return replace(result, latency_ms=1500)
        if self.fault == "over-budget":
            return replace(result, cost_microusd=self.maximum_cost_microusd + 1)
        if self.fault == "error":
            raise RuntimeError("simulated provider failure")
        return result


class Meter:
    """Single-process fixture ledger. Integer micro-dollars avoid float errors."""
    def __init__(self, limits: dict[str, int]):
        self.limits = dict(limits)
        self.reserved: Counter[str] = Counter()
        self.spent: Counter[str] = Counter()
        self.input_tokens: Counter[str] = Counter()
        self.output_tokens: Counter[str] = Counter()
        self.outcomes: Counter[tuple[str, str]] = Counter()

    def reserve(self, tenant: str, maximum: int) -> bool:
        if maximum < 0 or tenant not in self.limits:
            return False
        if self.spent[tenant] + self.reserved[tenant] + maximum > self.limits[tenant]:
            return False
        self.reserved[tenant] += maximum
        return True

    def reconcile(self, tenant: str, maximum: int, reply: ModelResult) -> None:
        # Real providers must report authoritative billable usage.
        if not (0 <= maximum <= self.reserved[tenant]
                and min(reply.cost_microusd, reply.input_tokens, reply.output_tokens) >= 0):
            raise ValueError("invalid reservation or usage")
        self.reserved[tenant] -= maximum
        self.spent[tenant] += reply.cost_microusd
        self.input_tokens[tenant] += reply.input_tokens
        self.output_tokens[tenant] += reply.output_tokens

    def uncertain_failure(self, tenant: str, maximum: int) -> None:
        # Conservative fixture reservation-to-charge conversion: unknown billing
        # must be reconciled against provider records in production.
        self.reserved[tenant] -= maximum
        self.spent[tenant] += maximum

    def record(self, tenant: str, result: Result) -> Result:
        self.outcomes[(tenant, result.status)] += 1
        return result


class DiscountCapability:
    """Versioned business-capability boundary: no generic model response exposed."""
    contract_version = "contract-discount/v1"
    lookup_latency_ms = 5  # Illustrative simulated clock value, not a benchmark.

    def __init__(self, identities: dict[str, Principal], documents: tuple[Document, ...],
                 model: QuoteModel, meter: Meter):
        self.identities = dict(identities)
        self.documents = documents
        self.model, self.meter = model, meter

    def answer(self, fixture_session: str, request: Request) -> Result:
        # These are only test session labels. A real service authenticates tokens
        # and derives identity/entitlements at a trusted policy boundary.
        principal = self.identities.get(fixture_session)
        if principal is None:
            return Result("DENIED", reason="unrecognized principal")
        tenant = principal.tenant

        def finish(status: Outcome, reason: str, *, latency: int = 0,
                   cost: int = 0) -> Result:
            return self.meter.record(tenant, Result(status, reason=reason,
                                                    latency_ms=latency,
                                                    cost_microusd=cost))

        if self.contract_version not in principal.capabilities:
            return finish("DENIED", "capability not permitted")
        if request.max_cost_microusd < 0 or request.max_latency_ms <= 0:
            return finish("DENIED", "invalid request bounds")

        # Tenant and reader entitlement come exclusively from the authenticated
        # fixture principal. Request contains no caller-supplied tenant override.
        candidates = [
            d for d in self.documents
            if d.tenant == tenant and d.product == request.product
            and d.current and principal.subject in d.readers
        ]
        if len(candidates) != 1:
            return finish("ABSTAIN", "no unique authorized current evidence",
                          latency=self.lookup_latency_ms)
        if self.lookup_latency_ms >= request.max_latency_ms:
            return finish("SLA_MISS", "lookup exhausted the latency budget",
                          latency=self.lookup_latency_ms)

        document = candidates[0]
        if not 0 <= document.discount_bps <= 10000:
            return finish("ABSTAIN", "invalid authoritative evidence")
        evidence = (Evidence(document.document_id, document.product,
                             document.discount_bps),)
        maximum = self.model.maximum_cost_microusd
        if maximum > request.max_cost_microusd or not self.meter.reserve(tenant, maximum):
            return finish("BUDGET", "inference budget unavailable")

        try:
            reply = self.model.propose(request.product, evidence)
        except Exception:
            # No raw provider exception logged or returned to the user.
            self.meter.uncertain_failure(tenant, maximum)
            return finish("ABSTAIN", "provider unavailable; charge provisional",
                          latency=self.lookup_latency_ms, cost=maximum)
        if not isinstance(reply, ModelResult) or any(
            type(value) is not int or value < 0 for value in (
                reply.input_tokens, reply.output_tokens, reply.latency_ms,
                reply.cost_microusd,
            )
        ):
            self.meter.uncertain_failure(tenant, maximum)
            return finish("ABSTAIN", "invalid usage; charge provisional", cost=maximum)
        # Preserve observed billing even if a faulty adapter exceeds its promise.
        self.meter.reconcile(tenant, maximum, reply)
        latency = self.lookup_latency_ms + reply.latency_ms
        if reply.cost_microusd > maximum or reply.cost_microusd > request.max_cost_microusd:
            return finish("BUDGET", "provider exceeded reservation",
                          latency=latency, cost=reply.cost_microusd)
        if latency > request.max_latency_ms:
            return finish("SLA_MISS", "result arrived after deadline",
                          latency=latency, cost=reply.cost_microusd)
        if (reply.evidence_id != document.document_id
                or type(reply.discount_bps) is not int
                or reply.discount_bps != document.discount_bps):
            return finish("ABSTAIN", "quality/evidence validation failed",
                          latency=latency, cost=reply.cost_microusd)
        return self.meter.record(
            tenant, Result("ANSWERED", reply.discount_bps, reply.evidence_id,
                           latency_ms=latency, cost_microusd=reply.cost_microusd)
        )


def fixtures(model: QuoteModel | None = None, budget: int = 15000) -> DiscountCapability:
    capability = DiscountCapability.contract_version
    identities = {
        "session-a": Principal("alice", "tenant-a", frozenset({capability})),
        "session-b": Principal("bob", "tenant-b", frozenset({capability})),
        "session-no-rights": Principal("carol", "tenant-a", frozenset()),
    }
    docs = (
        Document("contract-tenant-a", "tenant-a", "analytics", 1250, True,
                 frozenset({"alice"})),
        Document("contract-tenant-b", "tenant-b", "analytics", 2500, True,
                 frozenset({"bob"})),
        Document("restricted-a", "tenant-a", "secret-product", 6000, True,
                 frozenset({"administrator"})),
        Document("old-a", "tenant-a", "retired-product", 5000, False,
                 frozenset({"alice"})),
    )
    return DiscountCapability(identities, docs, model or FixtureModel(),
                              Meter({"tenant-a": budget, "tenant-b": budget}))


def main() -> None:
    service = fixtures()
    for label, session, request in [
        ("Tenant A", "session-a", Request("analytics")),
        ("Tenant B", "session-b", Request("analytics")),
        ("Unknown product", "session-a", Request("missing")),
        ("Restricted contract", "session-a", Request("secret-product")),
        ("Denied user", "session-no-rights", Request("analytics")),
        ("Budget refused", "session-a", Request("analytics", max_cost_microusd=100)),
        ("Latency miss", "session-a", Request("analytics", max_latency_ms=50)),
    ]:
        response = service.answer(session, request)
        if response.status == "ANSWERED":
            print(f"{label}: {response.status} {response.discount_bps / 100:.2f}% "
                  f"evidence={response.evidence_id}")
        else:
            print(f"{label}: {response.status} ({response.reason})")
    for tenant in ("tenant-a", "tenant-b"):
        print(f"Meter {tenant}: cost={service.meter.spent[tenant]} micro-USD; "
              f"tokens={service.meter.input_tokens[tenant] + service.meter.output_tokens[tenant]}; "
              f"answered={service.meter.outcomes[(tenant, 'ANSWERED')]}")

    fault = fixtures(FixtureModel("wrong-evidence"))
    result = fault.answer("session-a", Request("analytics"))
    print(f"Hallucinated evidence: {result.status} ({result.reason})")


if __name__ == "__main__":
    main()
