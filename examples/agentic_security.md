# A refund action gateway with revocable delegated authority

A runnable local policy gateway demonstrates tenant- and agent-bound grants, exact-parameter supervisor approval, monetary budgets, expiration, replay prevention and independent revocation.

## Run locally

Requires Python 3.10+ with the standard library. From this example directory:

```sh
python3 agentic_security.py
python3 -m unittest -v test_agentic_security
```

Expected demonstration output:

```text
Unapproved $120: DENY (valid exact-action approval required)
Changed approved amount: DENY (valid exact-action approval required)
Cross-tenant action: DENY (resource outside delegation)
Exact approved action: ALLOW; remaining=18000 cents
Replay: DENY (action already executed)
After revocation: DENY (delegation revoked)
```

The unittest suite has eight tests, including deterministic negative and failure-injection tests. Expected test summary: `Ran 8 tests` and `OK` (execution time varies). No AWS account, packages, API keys or network access are needed.

## What this example enforces

- A trusted clerk grants one named agent permission to refund one payment in one tenant, up to a cumulative ceiling and expiry.
- A separate supervisor approves the exact action for amounts above $100. Mutation of the approved action, replay, expired authority, and cross-tenant access are rejected before the balance changes.
- Revocation refuses subsequent operations, even if an approval remains valid. Concurrency tests establish that two grants cannot over-refund the shared resource in this local serialized model.

The agent proposes an action and calls the gateway; it does not decide authorization or have direct access to payment credentials.

## Threat boundaries and production integration

- All payment, role and identity data are fictional; this example performs no real refund, AWS call or network request. Integer cents and wall time supplied by an injectable test clock make the assertions reproducible.
- Caller IDs represent an authenticated server adapter's output. They must never be accepted from model-controlled request parameters in production. The in-process Python object is not a security sandbox: isolate gateway and tool executor in a separately authenticated service; deny direct access to the payment system.
- A lock serializes the toy policy checks and state mutation within one process. Distributed production implementations require transactionally enforced balance and budget limits at the authoritative business service, durable approvals and operation records, policy evaluation and revocation at the point of effect, and tested stale-authorization windows.
- The $100 threshold is per action, and the grant cap is cumulative. This illustrative policy does not address transaction splitting against per-case or period limits; add those aggregate rules at the authoritative service if required. Real scopes, approvers, expiration, and risk limits need review.

## Genuine GitHub references

- [Cedar authorization engine](https://github.com/cedar-policy/cedar): Maintainer repository containing the Cedar authorization engine and schema validator; useful for separating authorization logic from agent planning in a production policy decision point.
- [AWS sample for Cedar agentic AI authorization](https://github.com/aws-samples/sample-cedar-agentic-ai-authorization): Demonstrates multi-agent delegation-chain authorization using scoped on-behalf-of tokens and Cedar; relevant when replacing the demo's trusted identity fixture with real authentication and delegation. Its own README notes production requirements for validating agent attributes against authoritative sources.

These external repositories are independent reference implementations, not dependencies of this offline demonstration. Deploying their cloud resources or examples may require permissions and incur costs.

