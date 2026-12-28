# Durable action receipts, idempotency and reconciliation

Two independent local SQLite databases demonstrate atomic acceptance and outbox creation, a separately committed provider effect, an ambiguous timeout, recovery after restart, duplicate delivery prevention, and evidence coverage against provider records.

## Run locally

Requires Python 3.10+ with the standard library. From this example directory:

```sh
python3 agentic_compliance.py
python3 -m unittest -v test_agentic_compliance
```

Expected demonstration output:

```text
Lost provider response: UNKNOWN
Provider refund count: 1
Missing receipts: 1
Reconcile: CONFIRMED
Duplicate delivery: CONFIRMED
Provider refund count: 1
Remaining refundable balance: 18000 cents
Evidence gaps: 0
Evidence trail: ACCEPTED -> SUBMITTED -> UNKNOWN -> CONFIRMED
```

The unittest suite has eight tests, including deterministic negative and failure-injection tests. Expected test summary: `Ran 8 tests` and `OK` (execution time varies). No AWS account, packages, API keys or network access are needed.

## What this example establishes

- Acceptance stores the authorization contract, a content hash, an outbox record and an evidence event in one local transaction. A conflicting request using the same business key is rejected.
- The simulated provider atomically enforces its balance and records one result under a stable operation key. The deliberately lost response leaves the application in UNKNOWN, not FAILED.
- Reconciliation obtains authoritative provider evidence after a restart and records the receipt. Repeating a delivery does not create another refund, and an absent provider result is not treated as proof that retrying is safe.
- Tests detect a provider effect with no local operation, a mismatched receipt, and missing evidence. A separately simulated crash occurs after provider commit but before a receipt is recorded.

The local transaction and outbox do not promise distributed exactly-once execution. This example's safe retry behavior depends on the simulated provider's independent persistent idempotency.

## Threat boundaries and production integration

- This sample operates only on two temporary SQLite files. The provider is simulated and supports persistent idempotency for the complete test; real provider key scopes, retention windows, error semantics and consistency guarantees vary. It does not make real payments or call cloud services.
- AuthorizedAction is received from a hypothetical trusted authorization adapter. Its shape validation and populated approval ID are not proof of identity or authorization. Authenticate the caller, verify delegated authority, approvals and policy outside the model before accepting operations; protect the provider so the model cannot bypass the worker.
- The database transaction atomically creates a local operation and outbox item, not a distributed transaction. The example claims the outbox once and deliberately leaves unresolved operations for reconciliation, never retrying an ambiguous operation automatically. A production outbox needs a durable relay, recovery leases, ordering where relevant, monitored retries and escalation for irreconcilable effects.
- SQLite evidence is append-only by application convention, not immutable against administrators. The hash compares canonical action content rather than proving authenticity. Use independent, protected evidence and provider queries, access controls, appropriate retention and privacy, completeness checks, tested recovery, and a real authorized payment interface. The demo does not establish compliance certification.
- Coverage compares the complete synthetic provider's result population against the local journal (confirmed and rejected outcomes); production must define scope, freshness, pagination and rate limits, reconcile all relevant accounts and time windows, and track unresolved outcomes separately.

## Genuine GitHub references

- [AWS transactional outbox pattern sample](https://github.com/aws-samples/transactional-outbox-pattern): Reference implementation from AWS samples illustrates atomically recording database state and an associated outbox event, then relaying it to another service; relevant for replacing the local SQLite relay.
- [Powertools for AWS Lambda (Python) idempotency](https://github.com/aws-powertools/powertools-lambda-python/blob/develop/docs/utilities/idempotency.md): Maintainer documentation and runnable examples show persistent request deduplication and in-progress/completed states. Use its documented guarantees together with downstream idempotency and reconciliation; it cannot by itself make arbitrary external side effects exactly once.

These external repositories are independent reference implementations, not dependencies of this offline demonstration. Deploying their cloud resources or examples may require permissions and incur costs.

