# AUK31 Code Examples

**Build. Learn. Rise.**

Runnable companion implementations for [AUK31](https://auk31.com), an independent engineering publication. Each sample includes source, unit tests, documented behavior, expected output and upstream GitHub references. All nine examples run locally without cloud accounts, network calls, credentials or paid APIs.

## Examples

| Topic | Example and instructions | Code | Article |
|---|---|---|---|
| Agentic security | [A refund action gateway with revocable delegated authority](examples/agentic_security.md) | [Python](examples/agentic_security.py) · [Tests](examples/test_agentic_security.py) | [Read article](https://auk31.com/essays/agentic-security.html) |
| Token economics | [Meter verified outcomes from billed token usage](examples/token_optimization.md) | [Python](examples/token_optimization.py) · [Tests](examples/test_token_optimization.py) | [Read article](https://auk31.com/essays/token-optimization.html) |
| Agentic compliance | [Durable action receipts, idempotency and reconciliation](examples/agentic_compliance.md) | [Python](examples/agentic_compliance.py) · [Tests](examples/test_agentic_compliance.py) | [Read article](https://auk31.com/essays/agentic-compliance.html) |
| Enterprise AI | [Serve tenant-scoped intelligence with outcome and metering contracts](examples/enterprise_ai.md) | [Python](examples/enterprise_ai.py) · [Tests](examples/test_enterprise_ai.py) | [Read article](https://auk31.com/essays/enterprise-ai.html) |
| Model lifecycle | [Qualify, canary and roll back a model behind a typed refund assessment](examples/model_switching.md) | [Python](examples/model_switching.py) · [Tests](examples/test_model_switching.py) | [Read article](https://auk31.com/essays/model-switching.html) |
| Architecture | [Check account enrollment and declared control coverage](examples/scaling_securely_multi_account_aws_environments.md) | [Python](examples/scaling_securely_multi_account_aws_environments.py) · [Tests](examples/test_scaling_securely_multi_account_aws_environments.py) | [Read article](https://auk31.com/essays/scaling-securely-multi-account-aws-environments.html) |
| Cloud governance | [Deduplicate findings before human review](examples/from_chaos_to_control.md) | [Python](examples/from_chaos_to_control.py) · [Tests](examples/test_from_chaos_to_control.py) | [Read article](https://auk31.com/essays/from-chaos-to-control.html) |
| AI-assisted delivery | [Build a bounded failure diagnostic envelope](examples/supercharging_cicd_pipelines_with_amazon_q.md) | [Python](examples/supercharging_cicd_pipelines_with_amazon_q.py) · [Tests](examples/test_supercharging_cicd_pipelines_with_amazon_q.py) | [Read article](https://auk31.com/essays/supercharging-cicd-pipelines-with-amazon-q.html) |
| Cloud architecture | [Recover an interrupted CI build from durable, idempotent checkpoints](examples/running_cicd_workloads_utilizing_spot_instances.md) | [Python](examples/running_cicd_workloads_utilizing_spot_instances.py) · [Tests](examples/test_running_cicd_workloads_utilizing_spot_instances.py) | [Read article](https://auk31.com/essays/running-cicd-workloads-utilizing-spot-instances.html) |

## Run one example

Python 3.10+ is required (tested using Python 3.12). No dependencies to install.

```bash
cd examples
python3 token_optimization.py
python3 -m unittest -v test_token_optimization
```

## Run all examples and tests

From the root of this repository:

```bash
python3 verify.py
```

The verifier executes every demonstration, checks exact documented output, and executes every unit test. The original companion bundles, with an individual directory per example, are also available in the [AUK31 Code Library](https://auk31.com/examples.html).

These local reference implementations use synthetic fixtures, not live cloud resources. Review each example’s limitations and independently validate it in your environment before production deployment. Upstream code references are independently maintained.

Contact: [support@auk31.com](mailto:support@auk31.com).
