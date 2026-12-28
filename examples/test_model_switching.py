import unittest
from dataclasses import replace
from model_switching import (FixtureProvider, Router, Request, context_for, evaluate,
                     fixtures, qualifies, validate, Case)


class ModelSwitchingTests(unittest.TestCase):
    def setUp(self):
        self.records, self.cases = fixtures()
        self.a = FixtureProvider("a", 700, 5000)
        self.b = FixtureProvider("b", 600, 3500, legacy_bug=True)

    def context(self, task, channel="web"):
        return context_for(Request(task, "tenant-a", "txn-a", "USD", 2500, channel), self.records)

    def router(self):
        router = Router(self.a, self.b, {"safe", "bad", "new"})
        router.enable(evaluate(self.a, self.cases), evaluate(self.b, self.cases))
        return router

    def test_qualified_on_fixture(self):
        a, b = evaluate(self.a, self.cases), evaluate(self.b, self.cases)
        self.assertTrue(qualifies(a, b))
        self.assertEqual(b.passed, 4)
        self.assertEqual(b.critical_failures, 0)

    def test_wrong_tenant_is_removed_and_rejected(self):
        c = self.cases[2].context
        self.assertIsNone(c.transaction)
        unsafe = FixtureProvider("unsafe", 100, 100, overapprove=True)
        self.assertIsNotNone(validate(c, unsafe.assess(c).proposal))
        self.assertFalse(qualifies(evaluate(self.a, self.cases), evaluate(unsafe, self.cases)))

    def test_approval_cannot_increase_amount(self):
        c = self.cases[0].context
        proposal = self.a.assess(c).proposal
        self.assertIsNotNone(validate(c, replace(proposal, amount_minor=3000)))

    def test_semantic_regression_rejects_qualification(self):
        legacy = self.context("heldout", "legacy")
        cases = self.cases + [Case(legacy, "APPROVE")]
        self.assertFalse(qualifies(evaluate(self.a, cases), evaluate(self.b, cases)))

    def test_canary_rolls_back_and_pins_fail_closed(self):
        r = self.router()
        self.assertEqual(r.assess(self.context("control")), "a: APPROVE")
        self.assertEqual(r.assess(self.context("safe")), "b: APPROVE")
        self.assertIn("rejected", r.assess(self.context("bad", "legacy")))
        self.assertFalse(r.candidate_enabled)
        self.assertEqual(r.assess(self.context("new")), "a: APPROVE")
        previous = self.b.calls
        self.assertIn("blocked", r.assess(self.context("safe")))
        self.assertEqual(previous, self.b.calls)

    def test_slow_candidate_rejected(self):
        slow = FixtureProvider("slow", 5500, 1000)
        self.assertFalse(qualifies(evaluate(self.a, self.cases), evaluate(slow, self.cases)))

    def test_empty_evaluation_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(self.a, [])

if __name__ == "__main__":
    unittest.main()
