# A model substitution and canary rollback

Runnable companion to **Making Switching Models a Non-Event**.

This Python 3.10+ example is an offline fixture, not an integration with an actual AI service. It uses standard-library dataclasses and a provider protocol. No network, cloud credentials, dependencies or real transactions are needed.

## Run

From this directory:

```sh
python3 model_switching.py
python3 -m unittest -v test_model_switching
```

Expected example output:

```text
Offline: incumbent 4/4; candidate 4/4; qualifies=True
Canary: model-b: APPROVE
Legacy case: model-b: rejected (transaction, currency or policy mismatch)
Rollback: transaction, currency or policy mismatch
New request: model-a: APPROVE
Pinned request: model-b: blocked; restart at a safe checkpoint
No payment was attempted.
```

## What this illustrates

1. The business establishes typed requests and proposals, including transaction identity, currency, amount in minor units, and policy version.
2. A scoped context excludes another tenant's transaction. Two synthetic models implement the same `Assessor` protocol. The application independently checks their proposals against transaction ownership, balance and policy limits.
3. Both providers pass four synthetic labelled qualification cases. Synthetic response cost and latency are separately checked. The candidate has a deliberately uncovered schema-valid defect on a legacy channel.
4. A fixed canary cohort encounters the defect. The independent validator rejects the response and the router withdraws the candidate from new traffic. Previously pinned candidate requests are blocked rather than silently retried on the incumbent; resume only from a known safe checkpoint.
5. No refund is executed. The fixture deliberately separates proposal qualification from side effects.

The seven unit tests verify the qualifying fixture, wrong-tenant rejection, approval-amount validation, held-out semantic regression, canary rollback with stable pins, latency gate and empty evaluation rejection.

## Production limitations

- The providers are deterministic synthetic stubs, not real models. Fixture costs and latencies are illustrative, not measured performance or actual rates. Four cases do not establish statistical non-inferiority or safety. Expand qualification using representative labelled production slices and uncertainty bounds.
- This process is in-memory and serial. In production, authenticate tenant identity; use provider-specific schema parsing, authoritative transaction data, independently enforced policy, durable evaluation and release records, and distributed cohort routing.
- Implement bounded provider timeout, validated telemetry, runtime safety gates, loss-of-access handling, and durable configuration rollback. Rollback changes future routing, not committed business state. Use explicit workflow checkpoints, transaction idempotency and reconciliation for financial side effects.
- The reference repositories below are independently relevant examples, not dependencies or evidence of deployed performance for this local program.

## GitHub references (verified December 28, 2026)

- [AWS sample: Bedrock model evaluation](https://github.com/aws-samples/sample-bedrock-model-evaluation): side-by-side assessment of model outputs; relevant to replacing implementations behind a capability.
- [AWS AppConfig feature flags example](https://github.com/aws-samples/aws-appconfig-feature-flags): configuration-driven rollout and operational rollback concepts. Review and adapt its infrastructure before deploying; it is not required by this example.
