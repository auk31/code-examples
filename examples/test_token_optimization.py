import unittest
from decimal import Decimal
from token_optimization import report, fixture

class TestLedger(unittest.TestCase):
    def test_fixture(self):
        r = report(fixture())
        self.assertEqual((r["tasks"],r["verified"],r["calls"],r["duplicates"]),(3,2,4,1))
        self.assertEqual((r["input"],r["uncached"],r["cache_read"],r["cache_write"],r["output"]),
                         (26000,20000,5000,1000,1800))
        self.assertEqual(r["inference"],Decimal(".09225"))
        self.assertEqual(r["total"],Decimal("2.13225"))
        self.assertEqual(r["unit"],Decimal("1.066125"))
        self.assertEqual(r["per_task"]["task-3"],Decimal(".0355")) # failed task is still a cost
    def test_duplicate_delivery(self):
        data=fixture();data["calls"].pop()
        self.assertEqual(report(data)["total"],report(fixture())["total"])
    def test_conflicting_duplicate(self):
        data=fixture();data["calls"][-1]["output_tokens"]+=1
        with self.assertRaisesRegex(ValueError,"conflicting duplicate"):
            report(data)
    def test_invalid_cache_subsets(self):
        data=fixture();data["calls"][0]["cache_read_tokens"]=9001
        with self.assertRaisesRegex(ValueError,"subsets"):
            report(data)
    def test_zero_verified(self):
        data=fixture()
        for t in data["tasks"]:t["verified_success"]=False
        self.assertIsNone(report(data)["unit"])
    def test_unknown_price_version(self):
        data=fixture();data["calls"][0]["rate_id"]="unknown"
        with self.assertRaisesRegex(ValueError,"unknown"):
            report(data)
    def test_invalid_token_count(self):
        data=fixture();data["calls"][0]["output_tokens"]=-1
        with self.assertRaises(ValueError):report(data)
    def test_invalid_money(self):
        data=fixture();data["tasks"][0]["human_cost"]="NaN"
        with self.assertRaises(ValueError):report(data)

if __name__=="__main__":unittest.main()
