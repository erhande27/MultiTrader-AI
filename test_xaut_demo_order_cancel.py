import unittest
from decimal import Decimal

from xaut_demo_order_cancel import DemoOrderTestError, run


class FakeClient:
    demo = True

    def __init__(self):
        self.calls = []
        self.order_reads = 0

    def instrument(self, inst):
        return {"state": "live", "minSz": "0.0001", "lotSz": "0.0001", "tickSz": "0.01"}

    def request(self, method, path, params=None, body=None):
        self.calls.append((method, path, params, body))
        if path == "/api/v5/market/books":
            return [{"bids": [["3000", "1"]]}]
        if path == "/api/v5/trade/order":
            self.order_body = body
            return [{"ordId": "demo-order-1"}]
        if path == "/api/v5/trade/cancel-order":
            return [{"ordId": "demo-order-1", "sCode": "0"}]
        raise AssertionError(path)

    def order(self, inst, cl_ord_id):
        self.order_reads += 1
        return {"state": "canceled", "accFillSz": "0", "clOrdId": cl_ord_id}


class SafetyTests(unittest.TestCase):
    def test_refuses_live_client_before_any_request(self):
        client = FakeClient()
        client.demo = False
        with self.assertRaisesRegex(DemoOrderTestError, "demo client required"):
            run(client, approved=True)
        self.assertEqual(client.calls, [])

    def test_refuses_without_explicit_approval(self):
        client = FakeClient()
        with self.assertRaisesRegex(DemoOrderTestError, "explicitly approve"):
            run(client, approved=False)
        self.assertEqual(client.calls, [])

    def test_posts_only_limit_then_cancels_and_verifies_zero_fill(self):
        client = FakeClient()
        lines = run(client, approved=True, sleep=lambda _: None)
        self.assertEqual(client.order_body["ordType"], "post_only")
        self.assertEqual(client.order_body["side"], "buy")
        self.assertLessEqual(Decimal(client.order_body["sz"]), Decimal("0.001"))
        self.assertIn(("POST", "/api/v5/trade/cancel-order", None,
                       {"instId": "XAUT-USDT", "ordId": "demo-order-1"}), client.calls)
        self.assertTrue(any("zero fill verified" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
