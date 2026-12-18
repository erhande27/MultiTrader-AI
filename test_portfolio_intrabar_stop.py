import unittest
from dataclasses import replace
from unittest.mock import patch

import portfolio_backtester
from config import CONFIG


class HourlyStopExecutionTests(unittest.TestCase):
    def _run(self, hourly_candle):
        cfg = replace(CONFIG, strategy="breakout", timeframe_seconds=14400,
                      atr_stop=2.0, reward_ratio=2.0,
                      risk_per_trade=0.005, max_total_drawdown=0.05)
        strategy_rows = [
            (0, 100.0, 101.0, 99.0, 100.0),
            (14400, 100.0, 103.0, 97.0, 101.0),
        ]
        data = {"AAPL": ("stock", strategy_rows)}
        execution = {"AAPL": [hourly_candle]}
        signal = {"action": "BUY", "atr": 1.0, "score": 1.0}
        with patch("portfolio_backtester.strategy.analyze", return_value=signal), \
             patch("portfolio_backtester.sniper_guard.review",
                   return_value={"approved": True}), \
             patch("portfolio_backtester.opportunity_hunter.review",
                   return_value={"approved": True}):
            return portfolio_backtester.run(
                data, cfg, {"AAPL": 1}, execution_data=execution
            )

    def test_intrabar_hourly_stop_is_filled_at_stop_not_later_four_hour_open(self):
        result = self._run((14400, 100.0, 101.0, 97.0, 99.0))
        self.assertEqual(len(result["islemler"]), 1)
        trade = result["islemler"][0]
        self.assertEqual(trade["reason"], "STOP")
        self.assertAlmostEqual(trade["stop"], 98.0, places=6)
        self.assertAlmostEqual(trade["exit"], 98.0 * (1 - 0.0005), places=4)

    def test_hourly_gap_through_stop_still_fills_at_worse_open(self):
        result = self._run((14400, 96.0, 97.0, 94.0, 95.0))
        self.assertEqual(len(result["islemler"]), 1)
        trade = result["islemler"][0]
        self.assertEqual(trade["reason"], "STOP")
        self.assertAlmostEqual(trade["exit"], 96.0 * (1 - 0.0005), places=4)


if __name__ == "__main__":
    unittest.main()
