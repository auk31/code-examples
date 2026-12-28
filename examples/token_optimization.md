# Meter verified outcomes from billed token usage

An offline event-ledger example with Decimal pricing, independent task outcomes, retry accounting, and idempotent usage-event deduplication.

## Run locally

Requires Python 3.10+ and its standard library. From this example’s directory, run:

```sh
python3 token_optimization.py
python3 -m unittest -v test_token_optimization
```

No network access, dependencies, accounts, credentials or cloud charges are required.

## Expected demonstration output

```text
Attempted tasks: 3 | Verified successes: 2
Unique billed calls: 4 | Duplicate deliveries ignored: 1
Input: 26000 = 20000 uncached + 5000 cache-read + 1000 cache-write
Billable output: 1800
Inference cost: $0.092250
Other + human cost: $2.040000
Total workload cost: $2.132250
Cost per verified success: $1.066125
```

To export the input schema and feed the same ledger back into the program:

```sh
python3 token_optimization.py --fixture-json > usage.json
python3 token_optimization.py --input usage.json
```

The four unique calls contain 26,000 input tokens: 20,000 standard, 5,000 cache-read and 1,000 cache-write; 1,800 billable output tokens. The program prices each category exactly once. The 3 attempted tasks cost $2.132250 in total, including $2.00 human review, failed-task costs, and retry costs. Two verified successes yield $1.066125 per success.

## Scope and limitations

- Uses synthetic usage records, illustrative rates, and pre-supplied independent outcome results; it does not call a model, access credentials, measure actual customer spending, or verify outcome evidence.
- The fixture assumes cache-read and cache-write counts are disjoint subsets of total input; rate fields are replacement prices in USD per million tokens, not additive surcharges. Adapt each provider’s usage schema and pricing modifiers explicitly.
- The billable output count includes any chargeable reasoning tokens once. In production, reconcile authoritative billing, missing events and price versions; do not add the same usage from agent and child inference spans.
- The ledger is an in-memory demonstration, not a durable accounting or enterprise authorization system. Usage rates and success criteria belong in a reviewed, versioned catalog.

## Further reading: real upstream projects

- [OpenTelemetry GenAI inference conventions](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/client-inference.md): Defines inference instrumentation, including aggregate input/output token counts and cached input subsets; relevant to collecting provider-reported usage without double counting.
- [FinOps Open Cost and Usage Specification](https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS_Spec): Open, source-neutral cost and usage data specification; useful for normalizing actual billing and reconciling allocated technology cost across providers.
