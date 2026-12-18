import unittest
from decimal import Decimal

import okxgolddemo


class FakeClient:
    demo = True

    def __init__(self, state="live", available_usdt="100", available_xaut="0"):
        self.state = state
        self.usdt = Decimal(available_usdt)
        self.xaut = Decimal(available_xaut)
        self.sent = []
        self.orders = {}

    def instrument(self, inst):
        self.assert_inst(inst)
        return {"state": self.state, "minSz": "0.001", "lotSz": "0.000001"}

    def ticker(self, inst):
        self.assert_inst(inst)
        return 3624.0

    def available(self, ccy):
        return float(self.usdt if ccy == "USDT" else self.xaut)

    def market(self, inst, side, size, cl_ord_id):
        self.assert_inst(inst)
        self.sent.append((side, Decimal(str(size))))
        amount = Decimal(str(size))
        if side == "buy":
            self.xaut += amount
            self.usdt -= amount * Decimal("3624")
        else:
            self.xaut -= amount
            self.usdt += amount * Decimal("3624")
        self.orders[cl_ord_id] = {
            "state": "filled", "accFillSz": str(amount), "avgPx": "3624"
        }
        return {"ordId": str(len(self.sent))}

    def order(self, inst, cl_ord_id):
        self.assert_inst(inst)
        return self.orders[cl_ord_id]

    @staticmethod
    def assert_inst(inst):
        if inst != "XAUT-USDT":
            raise AssertionError(inst)


class Tests(unittest.TestCase):
    def test_demo_round_trip_sends_only_capped_buy_and_sell(self):
        client = FakeClient()
        ok, lines = okxgolddemo.run_round_trip(client, sleep=lambda _: None, now=123)
        self.assertTrue(ok)
        self.assertEqual(client.sent, [
            ("buy", Decimal("0.001")),
            ("sell", Decimal("0.001")),
        ])
        self.assertTrue(any("ALIM DOLDU" in line for line in lines))
        self.assertTrue(any("SATIS DOLDU" in line for line in lines))

    def test_preexisting_xaut_is_never_sold(self):
        client = FakeClient(available_xaut="0.005")
        ok, lines = okxgolddemo.run_round_trip(client, sleep=lambda _: None, now=124)
        self.assertTrue(ok)
        self.assertEqual(client.sent, [
            ("buy", Decimal("0.001")),
            ("sell", Decimal("0.001")),
        ])
        self.assertEqual(client.xaut, Decimal("0.005"))

    def test_live_account_is_blocked_before_any_order(self):
        client = FakeClient()
        client.demo = False
        with self.assertRaises(okxgolddemo.DemoTradeError):
            okxgolddemo.run_round_trip(client, sleep=lambda _: None, now=123)
        self.assertEqual(client.sent, [])

    def test_inactive_instrument_is_blocked(self):
        client = FakeClient(state="suspend")
        with self.assertRaises(okxgolddemo.DemoTradeError):
            okxgolddemo.run_round_trip(client, sleep=lambda _: None, now=123)
        self.assertEqual(client.sent, [])

    def test_insufficient_usdt_is_blocked(self):
        client = FakeClient(available_usdt="3.60")
        with self.assertRaises(okxgolddemo.DemoTradeError):
            okxgolddemo.run_round_trip(client, sleep=lambda _: None, now=123)
        self.assertEqual(client.sent, [])

    def test_no_sell_when_exchange_available_balance_below_minimum(self):
        client = FakeClient(available_xaut="0")
        # Fake buy creates exactly 0.001, so simulate base-currency fee after buy.
        original_market = client.market

        def market_with_fee(inst, side, size, cl_ord_id):
            result = original_market(inst, side, size, cl_ord_id)
            if side == "buy":
                client.xaut -= Decimal("0.0001")
            return result

        client.market = market_with_fee
        ok, lines = okxgolddemo.run_round_trip(client, sleep=lambda _: None, now=123)
        self.assertFalse(ok)
        self.assertEqual([side for side, _ in client.sent], ["buy"])
        self.assertTrue(any("SATIS GONDERILMEDI" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
