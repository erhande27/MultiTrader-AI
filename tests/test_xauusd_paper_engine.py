import unittest
from xauusd_paper_engine import XAUUSDPaperEngine


class XAUUSDPaperEngineTests(unittest.TestCase):
    def engine(self, **kwargs):
        defaults = dict(
            starting_balance=10000, risk_fraction=0.005,
            max_positions=4, max_symbol_positions=4,
            max_position_notional_fraction=0.10,
            fee_rate=0.0, slippage=0.0,
        )
        defaults.update(kwargs)
        return XAUUSDPaperEngine(**defaults)

    def open(self, engine, side="BUY", price=2000):
        result = engine.open_position("XAUUSD", side, price, 10, 1, "D1")
        self.assertTrue(result["approved"], result)
        return result["position"]

    def test_buy_open_close_flat_price_preserves_equity(self):
        e = self.engine()
        p = self.open(e, "BUY")
        self.assertAlmostEqual(e.equity(), 10000)
        trade = e.close_position(p["position_id"], 2000, "MANUAL", 2)
        self.assertAlmostEqual(trade["pnl"], 0)
        self.assertAlmostEqual(e.equity(), 10000)

    def test_sell_open_close_flat_price_preserves_equity_and_releases_collateral(self):
        e = self.engine()
        p = self.open(e, "SELL")
        self.assertAlmostEqual(e.equity(), 10000)
        self.assertLess(e.cash, 10000)
        trade = e.close_position(p["position_id"], 2000, "MANUAL", 2)
        self.assertAlmostEqual(trade["pnl"], 0)
        self.assertAlmostEqual(e.cash, 10000)
        self.assertAlmostEqual(e.equity(), 10000)

    def test_buy_equity_marks_price_increase_and_decrease(self):
        e = self.engine()
        p = self.open(e, "BUY")
        qty = p["quantity"]
        e.update_price("XAUUSD", 2010, 2)
        self.assertAlmostEqual(e.equity(), 10000 + qty * 10)
        e.update_price("XAUUSD", 1990, 3)
        self.assertAlmostEqual(e.equity(), 10000 - qty * 10)

    def test_sell_equity_marks_price_increase_and_decrease(self):
        e = self.engine()
        p = self.open(e, "SELL")
        qty = p["quantity"]
        e.update_price("XAUUSD", 1990, 2)
        self.assertAlmostEqual(e.equity(), 10000 + qty * 10)
        e.update_price("XAUUSD", 2010, 3)
        self.assertAlmostEqual(e.equity(), 10000 - qty * 10)

    def test_losing_buy_close_reduces_equity_by_realized_loss(self):
        e = self.engine()
        p = self.open(e, "BUY")
        trade = e.close_position(p["position_id"], 1990, "MANUAL", 2)
        self.assertLess(trade["pnl"], 0)
        self.assertAlmostEqual(e.equity(), 10000 + trade["pnl"])

    def test_profitable_sell_close_increases_equity_by_realized_profit(self):
        e = self.engine()
        p = self.open(e, "SELL")
        trade = e.close_position(p["position_id"], 1990, "MANUAL", 2)
        self.assertGreater(trade["pnl"], 0)
        self.assertAlmostEqual(e.equity(), 10000 + trade["pnl"])

    def test_multiple_open_sells_keep_equity_and_close_independently(self):
        e = self.engine(max_positions=4, max_symbol_positions=4)
        positions = [self.open(e, "SELL", 2000 + i) for i in range(3)]
        self.assertEqual(len(e.positions), 3)
        self.assertAlmostEqual(e.equity(), 10000)
        first = e.close_position(positions[0]["position_id"], 1990, "MANUAL", 2)
        self.assertGreater(first["pnl"], 0)
        self.assertEqual(len(e.positions), 2)
        self.assertAlmostEqual(e.equity(), 10000 + first["pnl"])

    def test_buy_and_sell_can_coexist_and_close_separately(self):
        e = self.engine()
        buy = self.open(e, "BUY")
        sell = self.open(e, "SELL")
        self.assertEqual(len(e.positions), 2)
        e.close_position(buy["position_id"], 2010, "MANUAL", 2)
        e.close_position(sell["position_id"], 1990, "MANUAL", 3)
        self.assertAlmostEqual(
            e.equity(),
            10000
            + e.trades[0]["pnl"]
            + e.trades[1]["pnl"],
        )

    def test_fees_are_counted_once_on_entry_and_exit(self):
        e = self.engine(fee_rate=0.001, slippage=0)
        p = self.open(e, "BUY")
        trade = e.close_position(p["position_id"], 2000, "MANUAL", 2)
        self.assertLess(trade["pnl"], 0)
        self.assertAlmostEqual(e.equity(), 10000 + trade["pnl"])

    def test_each_position_has_its_own_stop_and_target(self):
        e = self.engine()
        a = self.open(e, "BUY", 2000)
        b = self.open(e, "SELL", 2010)
        self.assertNotEqual(a["stop"], b["stop"])
        self.assertNotEqual(a["target"], b["target"])

    def test_position_limit_blocks_extra_trade(self):
        e = self.engine(max_positions=1, max_symbol_positions=1)
        self.assertTrue(e.open_position("XAUUSD", "BUY", 2000, 10, 1, "D1")["approved"])
        result = e.open_position("XAUUSD", "SELL", 2000, 10, 2, "D1")
        self.assertFalse(result["approved"])
        self.assertEqual(result["reason"], "MAX_OPEN_POSITIONS")

    def test_invalid_side_rejected(self):
        result = self.engine().open_position("XAUUSD", "HOLD", 2000, 10, 1, "D1")
        self.assertFalse(result["approved"])


if __name__ == "__main__":
    unittest.main()
