# Recover an interrupted CI build from durable, idempotent checkpoints

A local SQLite build-coordinator fixture that interrupts a worker, resumes from committed stage evidence, reconciles a lost completion acknowledgement, and accounts for all attempts.

## Run locally

Requires Python 3.10+ and its standard library. From this example’s directory, run:

```sh
python3 running_cicd_workloads_utilizing_spot_instances.py
python3 -m unittest -v test_running_cicd_workloads_utilizing_spot_instances
```

No network access, dependencies, accounts, credentials or cloud charges are required.

## Expected demonstration output

```text
build-a: interrupted before checkpoint: test
build-a: saved checkpoints = compile
build-a: final work committed, completion acknowledgement lost
build-a: verified after lost acknowledgement = True
build-b: On-Demand fallback completed = compile, test, package
build-c: interrupted before checkpoint: compile
Attempted builds: 3 | Verified builds: 2 | Metered attempts: 4
Simulated compute cost: $0.1990
Cost per verified build: $0.0995
```

The controller saves the compile checkpoint before the simulated Spot interruption. A new worker opens the SQLite state and runs only test and package. The completion message is lost after package commits; the controller independently verifies the stored digest sequence. A second build uses simulated On-Demand fallback. A third fails, but its metered time still counts. The ledger absorbs a duplicate usage delivery. Synthetic compute charges are $0.030 + $0.021 + $0.130 + $0.018 = $0.199; two verified builds cost $0.0995 each. The database is created in a temporary directory and removed on completion.

## Scope and limitations

- The stages calculate deterministic hashes as stand-ins for compile/test/package artifacts; no actual build tools, Spot capacity, AWS or Jenkins APIs, or service credentials are used.
- SQLite stands in for durable coordination and artifact metadata. The fixture’s verified result is a deterministic hash chain; a production build needs content-addressed artifact storage, source and toolchain provenance, independently evaluated test results, scoped permissions, and atomic or reconciled artifact publication.
- The simulated interruption raises a Python exception before a checkpoint and records synthetic elapsed time in a finally block. A real hard termination does not guarantee execution of cleanup code; ingest authoritative infrastructure usage and reconcile missing events independently.
- The example tests sequential retry and transactional checkpoint deduplication. It does not implement distributed leases, fencing for concurrent workers, automatic Spot provisioning, an interruption-event handler, fallback scheduling, or protection against a malicious worker.
- Fictional rates and synthetic elapsed time cover worker compute alone; add actual storage, controller, idle time, cost of delay, and other relevant costs for production economics.

## Further reading: real upstream projects

- [Jenkins EC2 Fleet plugin: capacity and idle scaling FAQ](https://github.com/jenkinsci/ec2-fleet-plugin/blob/master/docs/FAQ.md): Documents how Jenkins provisions eligible queued tasks and schedules idle agents for removal subject to minimum and maximum fleet sizes.
- [AWS Samples: Spot Interruption Insights](https://github.com/aws-samples/sample-spot-interruption-insights): An AWS-hosted event-driven example of collecting ASG Spot interruption warnings through EventBridge, SQS and Lambda. It is an external infrastructure project, not required to run this local fixture and may incur charges if deployed.
