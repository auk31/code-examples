# Build a bounded failure diagnostic envelope

Accept only a scoped CodePipeline FAILED event, minimize evidence to allowlisted diagnostic codes, and pass the envelope to an advisory-only deterministic assistant stub.

## Run locally

Python 3.10+ standard library only. No credentials, packages, network requests, or AWS charges. From this example directory:

```bash
python3 supercharging_cicd_pipelines_with_amazon_q.py
python3 -m unittest -v test_supercharging_cicd_pipelines_with_amazon_q
```

## Expected output

```json
{
  "envelope": {
    "pipeline": "orders",
    "execution_id": "12345678-1234-5678-abcd-12345678abcd",
    "attempt": 1,
    "evidence_codes": [
      "DEPENDENCY_TIMEOUT",
      "TEST_FAILURE"
    ],
    "permission": "ADVISE_ONLY"
  },
  "result": {
    "diagnosis": "Review failed test report",
    "route": "HUMAN_REVIEW",
    "deployment_changed": false
  }
}
```

## Scope and production caveats

- The local example never invokes Amazon Q, AWS APIs, network, or any deployment action. It is not an Amazon Q inference API or an actual automatic diagnostic pipeline.
- Authenticate and authorize the event source in EventBridge/IAM, retrieve execution-scoped evidence with least-privilege read-only permissions, classify or sanitize logs before exposure, cap collection time and size, record per-attempt idempotency durably, and adapt the envelope to the approved Amazon Q/Kiro or other supported interface. The allowlist intentionally discards raw text; absence of a code is not evidence of absence. Human approval and existing CI/CD gates remain authoritative.

## AWS documentation

- [CodePipeline state change event examples](https://docs.aws.amazon.com/codepipeline/latest/userguide/detect-state-changes-cloudwatch-events.html)
- [EventBridge CodePipeline reference](https://docs.aws.amazon.com/eventbridge/latest/ref/events-ref-codepipeline.html)

## Related official GitHub examples

- [Amazon Q Developer CLI source repository](https://github.com/aws/amazon-q-developer-cli): Official AWS repository for the terminal agent implementation and project history, not an API for the offline stub.
