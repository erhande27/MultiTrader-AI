import unittest
from dataclasses import replace

import broker
from config import CONFIG
from portfolio_backtester import _close_if_entry_candle_hit


class SameCandleExitTests(unittest.TestCase):
    def setUp(self):
        self.cfg = replace(
            CONFIG, starting_capital=1000.0, fee_rate=0.0, slippage=0.0,
            risk_per_trade=0.01, max_position_fraction=0.25,
            atr_stop=2.0, reward_ratio=2.0,
        )

    def open_buy(self):
        state = broker.new_state(self.cfg)
        position = broker.buy(state, "TEST", 100.0, 5.0, 1000, self.cfg)
        self.assertIsNotNone(position)
        return state

    def test_entry_candle_stop_is_not_ignored(self):
        state = self.open_buy()
        trade = _close_if_entry_candle_hit(
            state, "TEST", (1000, 100.0, 103.0, 89.0, 92.0), 1000, self.cfg
        )
        self.assertIsNotNone(trade)
        self.assertEqual(trade["reason"], "STOP")
        self.assertNotIn("TEST", state["positions"])
        self.assertLess(trade["pnl"], 0)

    def test_entry_candle_target_is_not_ignored(self):
        state = self.open_buy()
        trade = _close_if_entry_candle_hit(
            state, "TEST", (1000, 100.0, 121.0, 98.0, 118.0), 1000, self.cfg
        )
        self.assertIsNotNone(trade)
        self.assertEqual(trade["reason"], "KAR_AL")
        self.assertNotIn("TEST", state["positions"])
        self.assertGreater(trade["pnl"], 0)

    def test_stop_wins_when_stop_and_target_both_touch_same_candle(self):
        state = self.open_buy()
        trade = _close_if_entry_candle_hit(
            state, "TEST", (1000, 100.0, 121.0, 89.0, 105.0), 1000, self.cfg
        )
        self.assertEqual(trade["reason"], "STOP")

    def test_position_remains_open_when_no_exit_level_is_touched(self):
        state = self.open_buy()
        trade = _close_if_entry_candle_hit(
            state, "TEST", (1000, 100.0, 105.0, 95.0, 103.0), 1000, self.cfg
        )
        self.assertIsNone(trade)
        self.assertIn("TEST", state["positions"])
        self.assertEqual(state["positions"]["TEST"]["last_price"], 103.0)


if __name__ == "__main__":
    unittest.main()
