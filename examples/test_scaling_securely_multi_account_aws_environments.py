import copy
import unittest
from scaling_securely_multi_account_aws_environments import ACCOUNTS, BASELINES, CONTROLS, audit


class AuditTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual([r["result"] for r in audit(ACCOUNTS, BASELINES, CONTROLS)],
                         ["PASS", "REVIEW"])

    def test_drift(self):
        controls = copy.deepcopy(CONTROLS)
        controls["enabledControls"][0]["driftStatusSummary"]["driftStatus"] = "DRIFTED"
        self.assertEqual([r["result"] for r in audit(ACCOUNTS, BASELINES, controls)],
                         ["REVIEW", "REVIEW"])

    def test_partial_inventory(self):
        with self.assertRaises(ValueError):
            audit(dict(ACCOUNTS, NextToken="next"), BASELINES, CONTROLS)

    def test_unknown_state(self):
        accounts = {"Accounts": [{"Id": "111111111111"}]}
        self.assertEqual(audit(accounts, BASELINES, CONTROLS)[0]["result"], "REVIEW")
