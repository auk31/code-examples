import copy
import unittest
from from_chaos_to_control import FINDINGS, review_queue


class RoutingTests(unittest.TestCase):
    def test_duplicate_and_resolved(self):
        rows = review_queue(FINDINGS)
        self.assertEqual([(x["id"], x["route"]) for x in rows],
                         [("example-1", "SECURITY_REVIEW"), ("example-3", "OWNER_REVIEW")])
        self.assertEqual(rows, review_queue(reversed(FINDINGS)))

    def test_conflict_at_same_time(self):
        conflict = copy.deepcopy(FINDINGS[0])
        conflict["Workflow"]["Status"] = "RESOLVED"
        self.assertEqual(review_queue([FINDINGS[0], conflict])[0]["route"], "VERIFY_CONFLICT")

    def test_products_do_not_collide(self):
        other = dict(FINDINGS[0], ProductArn="arn:aws:securityhub:us-east-1::product/aws/guardduty")
        self.assertEqual(len(review_queue([FINDINGS[0], other])), 2)
