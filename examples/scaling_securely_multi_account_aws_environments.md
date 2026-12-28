# Check account enrollment and declared control coverage

Compare direct OU membership against account-level baseline and an expected OU control. Missing, drifted or incomplete evidence cannot silently pass.

## Run locally

Python 3.10+ standard library only. No credentials, packages, network requests, or AWS charges. From this example directory:

```bash
python3 scaling_securely_multi_account_aws_environments.py
python3 -m unittest -v test_scaling_securely_multi_account_aws_environments
```

## Expected output

```json
[
  {
    "account": "111111111111",
    "result": "PASS",
    "reasons": []
  },
  {
    "account": "222222222222",
    "result": "REVIEW",
    "reasons": [
      "account baseline not confirmed"
    ]
  }
]
```

## Scope and production caveats

- This is a synthetic single-OU fixture with illustrative ARNs, not an AWS API client. PASS means only that the selected evidence agrees; it does not prove compliance or that every guardrail works.
- Collect every page of Organizations ListAccountsForParent, Control Tower ListEnabledBaselines (includeChildren=true where required), and ListEnabledControls in the landing zone home Region. Walk nested OUs, reconcile inherited controls, check baseline versions and drift, explicitly inventory management-account exceptions, and test actual policy enforcement. A control with NOT_CHECKING cannot be considered drift-verified by this example.

## AWS documentation

- [Organizations ListAccountsForParent](https://docs.aws.amazon.com/organizations/latest/APIReference/API_ListAccountsForParent.html)
- [Control Tower ListEnabledBaselines](https://docs.aws.amazon.com/controltower/latest/APIReference/API_ListEnabledBaselines.html)
- [Control Tower ListEnabledControls](https://docs.aws.amazon.com/controltower/latest/APIReference/API_ListEnabledControls.html)
- [Control drift summary](https://docs.aws.amazon.com/controltower/latest/APIReference/API_DriftStatusSummary.html)

## Related official GitHub examples

- [Control Tower Account Factory for Terraform](https://github.com/aws-ia/terraform-aws-control_tower_account_factory): AWS IA repository for repeatable account provisioning; complementary to evidence-driven enrollment checks.
