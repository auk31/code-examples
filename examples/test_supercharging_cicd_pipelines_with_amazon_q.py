import copy
import unittest
from supercharging_cicd_pipelines_with_amazon_q import EVENT, EVIDENCE, diagnostic_envelope, deterministic_stub


class DiagnosticTests(unittest.TestCase):
    def test_only_allowlisted_codes(self):
        env = diagnostic_envelope(EVENT, EVIDENCE + ["password=secret", "TEST_FAILURE"])
        self.assertEqual(env["evidence_codes"], ["DEPENDENCY_TIMEOUT", "TEST_FAILURE"])
        self.assertFalse(deterministic_stub(env)["deployment_changed"])

    def test_nonfailure_ignored(self):
        event = copy.deepcopy(EVENT)
        event["detail"]["state"] = "SUCCEEDED"
        self.assertIsNone(diagnostic_envelope(event, EVIDENCE))

    def test_scope_rejection(self):
        with self.assertRaises(ValueError):
            diagnostic_envelope(dict(EVENT, account="222222222222"), EVIDENCE)

    def test_budget_and_attempt(self):
        envelope = diagnostic_envelope(EVENT, EVIDENCE + ["BUILD_TIMEOUT"] * 20)
        self.assertEqual(len(envelope["evidence_codes"]), 2)
        event = copy.deepcopy(EVENT)
        event["detail"]["pipeline-execution-attempt"] = float("nan")
        with self.assertRaises(ValueError):
            diagnostic_envelope(event, EVIDENCE)
