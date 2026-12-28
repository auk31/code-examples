import unittest
from dataclasses import replace
from enterprise_ai import FixtureModel, Request, fixtures


class IntelligenceServiceTests(unittest.TestCase):
    def test_tenant_scoped_answers_and_meter(self):
        service = fixtures()
        a = service.answer("session-a", Request("analytics"))
        b = service.answer("session-b", Request("analytics"))
        self.assertEqual((a.status, a.discount_bps, a.evidence_id),
                         ("ANSWERED", 1250, "contract-tenant-a"))
        self.assertEqual((b.status, b.discount_bps, b.evidence_id),
                         ("ANSWERED", 2500, "contract-tenant-b"))
        self.assertEqual(service.meter.spent["tenant-a"], 4500)
        self.assertEqual(service.meter.spent["tenant-b"], 4500)
        self.assertEqual(service.meter.input_tokens["tenant-a"], 120)

    def test_missing_restricted_stale_and_denied_never_call_model(self):
        model = FixtureModel()
        service = fixtures(model)
        for product in ["missing", "secret-product", "retired-product"]:
            self.assertEqual(service.answer("session-a", Request(product)).status, "ABSTAIN")
        self.assertEqual(service.answer("session-no-rights", Request("analytics")).status, "DENIED")
        self.assertEqual(service.answer("forged-session", Request("analytics")).status, "DENIED")
        self.assertEqual(model.calls, 0)

    def test_ambiguous_contract_abstains(self):
        model = FixtureModel()
        service = fixtures(model)
        duplicate = replace(service.documents[0], document_id="contract-duplicate")
        service.documents += (duplicate,)
        self.assertEqual(service.answer("session-a", Request("analytics")).status, "ABSTAIN")
        self.assertEqual(model.calls, 0)

    def test_bad_evidence_or_value_suppresses_output_and_meters_cost(self):
        for fault in ("wrong-value", "wrong-evidence"):
            with self.subTest(fault=fault):
                service = fixtures(FixtureModel(fault))
                result = service.answer("session-a", Request("analytics"))
                self.assertEqual(result.status, "ABSTAIN")
                self.assertIsNone(result.discount_bps)
                self.assertIsNone(result.evidence_id)
                self.assertEqual(service.meter.spent["tenant-a"], 4500)

    def test_request_and_tenant_budget_enforcement(self):
        model = FixtureModel()
        service = fixtures(model, budget=9000)
        self.assertEqual(service.answer("session-a", Request("analytics", 100)).status, "BUDGET")
        self.assertEqual(model.calls, 0)
        self.assertEqual(service.answer("session-a", Request("analytics")).status, "ANSWERED")
        self.assertEqual(service.answer("session-a", Request("analytics")).status, "BUDGET")
        self.assertEqual(model.calls, 1)
        self.assertEqual(service.meter.reserved["tenant-a"], 0)
        self.assertEqual(service.answer("session-b", Request("analytics")).status, "ANSWERED")

    def test_late_response_not_served_but_charged(self):
        service = fixtures(FixtureModel("slow"))
        result = service.answer("session-a", Request("analytics"))
        self.assertEqual(result.status, "SLA_MISS")
        self.assertIsNone(result.discount_bps)
        self.assertEqual(result.latency_ms, 1505)
        self.assertEqual(service.meter.spent["tenant-a"], 4500)

    def test_overrun_is_rejected_but_actual_cost_retained(self):
        service = fixtures(FixtureModel("over-budget"))
        result = service.answer("session-a", Request("analytics"))
        self.assertEqual(result.status, "BUDGET")
        self.assertEqual(service.meter.spent["tenant-a"], 6001)
        self.assertEqual(service.meter.reserved["tenant-a"], 0)

    def test_failure_retains_provisional_charge(self):
        service = fixtures(FixtureModel("error"))
        result = service.answer("session-a", Request("analytics"))
        self.assertEqual(result.status, "ABSTAIN")
        self.assertEqual(service.meter.spent["tenant-a"], 6000)
        self.assertEqual(service.meter.reserved["tenant-a"], 0)


if __name__ == "__main__":
    unittest.main()
