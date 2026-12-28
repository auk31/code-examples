from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from agentic_compliance import (Conflict, Journal, Provider, SimulatedCrash,
                     fixture, payment_fields)


class ComplianceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.provider = Provider(self.root / "provider.db")
        self.journal = Journal(self.root / "journal.db")

    def tearDown(self):
        self.journal.close()
        self.provider.close()
        self.tmp.cleanup()

    def restart_journal(self):
        self.journal.close()
        self.journal = Journal(self.root / "journal.db")

    def test_atomic_acceptance_and_binding(self):
        action = fixture()
        key = self.journal.accept(action)
        self.assertEqual(self.journal.accept(action), key)
        with self.assertRaises(Conflict):
            self.journal.accept(replace(action, cents=12_100))
        with self.assertRaises(Conflict):
            self.journal.accept(replace(action, approval_id="different"))
        self.assertEqual(self.journal.status(key)["state"], "PENDING")
        self.assertEqual(self.journal.events(key), ["ACCEPTED"])
        self.assertEqual(self.journal.db.execute(
            "SELECT COUNT(*) FROM outbox").fetchone()[0], 1)

    def test_timeout_reconciliation_no_double_refund(self):
        key = self.journal.accept(fixture())
        self.assertIsNone(self.journal.dispatch(key, self.provider, lose_response=True))
        self.assertEqual(self.journal.status(key)["state"], "UNKNOWN")
        self.assertEqual(self.provider.balance(), 18_000)
        self.assertEqual(self.journal.coverage(self.provider)["missing_receipts"], [key])
        self.restart_journal()
        receipt = self.journal.reconcile(key, self.provider)
        self.assertEqual(receipt["status"], "CONFIRMED")
        self.assertEqual(self.journal.dispatch(key, self.provider), receipt)
        self.assertEqual(self.provider.balance(), 18_000)
        self.assertEqual(len(self.provider.all_receipts()), 1)
        self.assertEqual(self.journal.events(key),
                         ["ACCEPTED", "SUBMITTED", "UNKNOWN", "CONFIRMED"])
        self.assertEqual(self.journal.coverage(self.provider)["missing_receipts"], [])

    def test_crash_after_provider_commit(self):
        key = self.journal.accept(fixture())
        with self.assertRaises(SimulatedCrash):
            self.journal.dispatch(key, self.provider, crash=True)
        self.assertEqual(self.journal.status(key)["state"], "SUBMITTED")
        self.restart_journal()
        self.assertEqual(self.journal.dispatch(key, self.provider)["status"], "CONFIRMED")
        self.assertEqual(self.provider.balance(), 18_000)

    def test_absent_result_does_not_blindly_retry(self):
        class UnavailableProvider:
            def submit(self, *_args, **_kwargs):
                raise TimeoutError("transport failure")
            def find(self, _key):
                return None

        key = self.journal.accept(fixture())
        self.assertIsNone(self.journal.dispatch(key, UnavailableProvider()))
        self.assertIsNone(self.journal.dispatch(key, self.provider))
        self.assertEqual(self.journal.status(key)["state"], "UNKNOWN")
        self.assertEqual(self.provider.balance(), 30_000)

    def test_provider_duplicate_and_parameter_mismatch(self):
        key = self.journal.accept(fixture())
        pay = payment_fields(asdict(fixture()))
        a = self.provider.submit(key, pay)
        self.assertEqual(self.provider.submit(key, pay), a)
        with self.assertRaises(Conflict):
            self.provider.submit(key, dict(pay, cents=12_100))
        self.assertEqual(self.provider.balance(), 18_000)

    def test_wrong_provider_receipt_cannot_confirm(self):
        key = self.journal.accept(fixture())
        self.journal.dispatch(key, self.provider, lose_response=True)
        bad = dict(self.provider.find(key), cents=12_100)
        with self.assertRaises(Conflict):
            self.journal._record_receipt(key, bad)
        self.assertEqual(self.journal.status(key)["state"], "UNKNOWN")

    def test_independent_reconciliation_detects_orphan(self):
        action = fixture("orphan", 500)
        self.provider.submit(action.key(), payment_fields(asdict(action)))
        self.assertEqual(self.journal.coverage(self.provider)["unrecorded_effects"],
                         [action.key()])

    def test_rejected_payment_has_receipt_and_no_effect_on_balance(self):
        key = self.journal.accept(fixture(cents=30_001))
        receipt = self.journal.dispatch(key, self.provider)
        self.assertEqual(receipt["status"], "REJECTED")
        self.assertEqual(self.journal.status(key)["state"], "REJECTED")
        self.assertEqual(self.provider.balance(), 30_000)
        self.assertEqual(self.journal.coverage(self.provider)["missing_receipts"], [])


if __name__ == "__main__":
    unittest.main()
