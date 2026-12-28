from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from agentic_security import Denied, Gateway, Refund


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        self.gateway = Gateway(lambda: self.now)
        self.grant = self.gateway.grant(
            "clerk", "agent-a", "shop-a", "p-903", 20_000)
        self.action = Refund("a-1", "shop-a", "p-903", 12_000)

    def test_approval_required_and_exact_binding(self):
        with self.assertRaisesRegex(Denied, "approval required"):
            self.gateway.execute("agent-a", self.grant, self.action)
        aid = self.gateway.approve("supervisor-a", self.grant, self.action)
        for mutated in (replace(self.action, cents=12_100),
                        replace(self.action, action_id="other")):
            with self.assertRaises(Denied):
                self.gateway.execute("agent-a", self.grant, mutated, aid)
        self.assertEqual(self.gateway.remaining("supervisor-a", "shop-a", "p-903"),
                         30_000)
        self.assertEqual(self.gateway.execute(
            "agent-a", self.grant, self.action, aid), 18_000)

    def test_cross_tenant_and_identity_binding(self):
        with self.assertRaises(Denied):
            self.gateway.execute("agent-a", self.grant,
                                 replace(self.action, tenant="shop-b", cents=100))
        with self.assertRaises(Denied):
            self.gateway.execute("agent-a2", self.grant,
                                 replace(self.action, cents=100))
        with self.assertRaises(Denied):
            self.gateway.approve("supervisor-b", self.grant, self.action)

    def test_no_self_approval_or_agent_grant(self):
        with self.assertRaises(Denied):
            self.gateway.approve("agent-a", self.grant, self.action)
        with self.assertRaises(Denied):
            self.gateway.grant("agent-a", "agent-a", "shop-a", "p-903", 100)

    def test_expiry(self):
        aid = self.gateway.approve("supervisor-a", self.grant, self.action, ttl=2)
        self.now += 2
        with self.assertRaises(Denied):
            self.gateway.execute("agent-a", self.grant, self.action, aid)
        self.now += 58
        with self.assertRaisesRegex(Denied, "expired"):
            self.gateway.execute("agent-a", self.grant,
                                 replace(self.action, cents=100))

    def test_revocation_blocks_even_existing_approval(self):
        aid = self.gateway.approve("supervisor-a", self.grant, self.action)
        self.gateway.revoke("supervisor-a", self.grant)
        with self.assertRaisesRegex(Denied, "revoked"):
            self.gateway.execute("agent-a", self.grant, self.action, aid)
        self.assertEqual(self.gateway.remaining("supervisor-a", "shop-a", "p-903"),
                         30_000)

    def test_cumulative_budget_replay_and_currency(self):
        small = replace(self.action, cents=10_000)
        self.gateway.execute("agent-a", self.grant, small)
        with self.assertRaisesRegex(Denied, "already executed"):
            self.gateway.execute("agent-a", self.grant, small)
        with self.assertRaisesRegex(Denied, "currency mismatch"):
            self.gateway.execute("agent-a", self.grant,
                                 replace(small, action_id="a-2", currency="EUR"))
        self.gateway.execute("agent-a", self.grant, replace(small, action_id="a-2"))
        with self.assertRaisesRegex(Denied, "budget"):
            self.gateway.execute("agent-a", self.grant,
                                 replace(small, action_id="a-3", cents=1))

    def test_concurrent_grants_cannot_overrefund_shared_payment(self):
        second = self.gateway.grant(
            "clerk", "agent-a2", "shop-a", "p-903", 20_000)
        a = replace(self.action, cents=20_000)
        b = replace(a, action_id="b-1")
        aa = self.gateway.approve("supervisor-a", self.grant, a)
        ba = self.gateway.approve("supervisor-a", second, b)
        barrier = Barrier(2)

        def worker(caller, grant_id, action, approval):
            barrier.wait(timeout=5)
            try:
                self.gateway.execute(caller, grant_id, action, approval)
                return "allow"
            except Denied:
                return "deny"

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, "agent-a", self.grant, a, aa),
                       pool.submit(worker, "agent-a2", second, b, ba)]
            self.assertEqual(sorted(f.result(timeout=5) for f in futures),
                             ["allow", "deny"])
        self.assertEqual(self.gateway.remaining("supervisor-a", "shop-a", "p-903"),
                         10_000)

    def test_amount_validation(self):
        for value in (0, -100, 1.5, True):
            with self.assertRaises(Denied):
                self.gateway.execute("agent-a", self.grant,
                                     replace(self.action, cents=value))


if __name__ == "__main__":
    unittest.main()
