# An intelligence capability with tenant isolation and outcome metering

Runnable companion to **Defining Enterprise AI: Intelligence as a Service**.

This Python 3.10+ standard-library example runs entirely offline. The fixture answers a narrow question about a negotiated contract discount. All identity labels, documents, costs, token usage and simulated elapsed times are synthetic. It does not use credentials, network services, an LLM or cloud resources.

## Run

From this directory:

```sh
python3 enterprise_ai.py
python3 -m unittest -v test_enterprise_ai
```

Expected example output:

```text
Tenant A: ANSWERED 12.50% evidence=contract-tenant-a
Tenant B: ANSWERED 25.00% evidence=contract-tenant-b
Unknown product: ABSTAIN (no unique authorized current evidence)
Restricted contract: ABSTAIN (no unique authorized current evidence)
Denied user: DENIED (capability not permitted)
Budget refused: BUDGET (inference budget unavailable)
Latency miss: SLA_MISS (result arrived after deadline)
Meter tenant-a: cost=9000 micro-USD; tokens=276; answered=1
Meter tenant-b: cost=4500 micro-USD; tokens=138; answered=1
Hallucinated evidence: ABSTAIN (quality/evidence validation failed)
```

## What this illustrates

- A domain capability exposes a typed result and contract version, not an arbitrary model string. The request contains the product and task bounds, not a caller-selected tenant.
- A trusted fixture identity decides which capability and tenant-scoped records may be read. No model sees cross-tenant, stale or unauthorized records. The service abstains on missing or ambiguous evidence.
- A deterministic validator checks the proposed value and exact evidence identifier. An invalid or late answer is not exposed, even though its simulated inference charge is included in usage.
- A task budget and per-tenant ledger reserve a maximum cost before inference and account for actual fixture usage. Unknown provider billing is conservatively recorded as a provisional charge. A model that violates its declared reservation causes rejection and records the greater cost; a reservation is not a guarantee against an untrusted provider overrun.

Eight unit tests demonstrate permitted tenant-specific outcomes, refusal of forged or unauthorized access without inference, stale/missing/ambiguous evidence, rejection of incorrect values and evidence IDs, request and tenant budget admission, deadline failure, over-budget accounting and conservative unknown-charge handling.

## Production limitations

- The fixture identity map is illustrative, not an authentication system. Use an authenticated identity provider, independent resource-level authorization and tenant isolation. Enforce access before retrieval and revalidate at completion when permissions can change.
- The meter is serial and in-memory, not an atomic distributed financial ledger. Use transactional reservations, idempotency keys, immutable usage records, authoritative provider billing reconciliation, and per-tenant concurrency controls. All fixture prices and token counts are illustrative.
- The latency test uses deterministic fixture milliseconds to demonstrate outcome rejection; it does not cancel a real synchronous provider call or prove a service-level objective. Use real monotonic deadlines, bounded SDK timeouts, cancellation where supported, and measured service SLIs including retries and human review.
- A simple exact lookup of a known contract discount should normally use deterministic code rather than AI. The fixture makes the service contract and trust boundaries explicit so the same pattern can constrain a genuinely model-dependent capability, such as evidence-based interpretation of unstructured terms.
- These reference repositories demonstrate relevant production patterns and specifications; they are not dependencies for this example and do not make it production-ready.

## GitHub references (verified December 28, 2026)

- [AWS SaaS Factory dynamic policy generation](https://github.com/aws-samples/aws-saas-factory-dynamic-policy-generation): demonstrates scoped temporary credentials and tenant resource access.
- [AWS SaaS Factory serverless SaaS reference solution](https://github.com/aws-samples/aws-saas-factory-ref-solution-serverless-saas): broader tenant identity, isolation, observability and deployment architecture.
- [OpenTelemetry GenAI inference semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/client-inference.md): model inference latency and token telemetry conventions; these are evolving, so pin a version in production.
- [FinOps Open Cost and Usage Specification](https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS_Spec): a source-neutral specification for actual cost and usage normalization.
