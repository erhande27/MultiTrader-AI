import unittest
from xauusd_paper_engine import XAUUSDPaperEngine


class XAUUSDPaperEngineTests(unittest.TestCase):
    def engine(self, **kwargs):
        defaults = dict(starting_balance=10000, risk_fraction=0.005,
                        max_positions=4, max_symbol_positions=4,
                        max_position_notional_fraction=0.10,
                        fee_rate=0.0, slippage=0.0)
        defaults.update(kwargs)
        return XAUUSDPaperEngine(**defaults)

    def test_opens_long_and_short_independently(self):
        e = self.engine()
        long = e.open_position("XAUUSD", "BUY", 2000, 10, 1, "D1")
        short = e.open_position("XAUUSD", "SELL", 2000, 10, 2, "D1")
        self.assertTrue(long["approved"])
        self.assertTrue(short["approved"])
        self.assertEqual(len(e.positions), 2)
        self.assertEqual({p.side for p in e.positions.values()}, {"BUY", "SELL"})

    def test_each_position_has_its_own_stop_and_target(self):
        e = self.engine()
        a = e.open_position("XAUUSD", "BUY", 2000, 10, 1, "D1")["position"]
        b = e.open_position("XAUUSD", "SELL", 2010, 5, 2, "D1")["position"]
        self.assertNotEqual(a["stop"], b["stop"])
        self.assertNotEqual(a["target"], b["target"])

    def test_long_stop_closes_only_long_position(self):
        e = self.engine()
        a = e.open_position("XAUUSD", "BUY", 2000, 10, 1, "D1")["position"]
        b = e.open_position("XAUUSD", "SELL", 2000, 10, 2, "D1")["position"]
        closed = e.update_price("XAUUSD", 1979, 3)
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["position_id"], a["position_id"])
        self.assertIn(b["position_id"], e.positions)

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
