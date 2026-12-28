# Deduplicate findings before human review

Reduce repeated ASFF observations to the newest version per finding identifier pair; avoid routing resolved findings and surface ambiguous versions.

## Run locally

Python 3.10+ standard library only. No credentials, packages, network requests, or AWS charges. From this example directory:

```bash
python3 from_chaos_to_control.py
python3 -m unittest -v test_from_chaos_to_control
```

## Expected output

```json
[
  {
    "product": "arn:aws:securityhub:us-east-1::product/aws/securityhub",
    "id": "example-1",
    "route": "SECURITY_REVIEW"
  },
  {
    "product": "arn:aws:securityhub:us-east-1::product/aws/securityhub",
    "id": "example-3",
    "route": "OWNER_REVIEW"
  }
]
```

## Scope and production caveats

- Offline synthetic projections of Security Hub CSPM ASFF findings, not complete import requests; this does not call Security Hub or remediate anything.
- Production pipelines need durable per-finding version storage, atomic writes, tenant/account and Region scoping, retry-safe downstream ticket creation, routing policy, dead-letter queues and audited overrides. Do not treat UpdatedAt alone as a universal change-feed sequence: use authoritative current-state reconciliation, particularly for workflow-only updates and stale/replayed events. This example illustrates a bounded batch, and equal-timestamp conflicts require review.

## AWS documentation

- [ASFF reference](https://docs.aws.amazon.com/securityhub/latest/userguide/securityhub-findings-format.html)
- [Filtering findings](https://docs.aws.amazon.com/securityhub/latest/userguide/securityhub-findings-manage.html)
- [Finding workflow state](https://docs.aws.amazon.com/securityhub/latest/userguide/findings-workflow-status.html)

## Related official GitHub examples

- [Automated Security Response on AWS](https://github.com/aws-solutions/automated-security-response-on-aws): AWS Solutions publishes a Security Hub integration and a library of remediation playbooks; production integration beyond this offline review queue.
