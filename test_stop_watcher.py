import unittest
from dataclasses import replace

import broker
import stop_watcher
from config import CONFIG

NOW = 1_750_000_000


class StopWatcherTests(unittest.TestCase):
    def setUp(self):
        self.cfg = replace(CONFIG, fee_rate=0.0, slippage=0.0)
        self.state = broker.new_state(self.cfg)
        self.position = broker.buy(self.state, "BTC-USD", 100.0, 1.0, 1, self.cfg)
        self.assertIsNotNone(self.position)

    def test_stop_is_triggered_without_waiting_for_hourly_candle(self):
        quote = {"timestamp": NOW - 10, "open": 97.0, "high": 99.0,
                 "low": 96.0, "price": 97.0}
        result = stop_watcher.check_positions(
            self.state, lambda market, symbol: quote,
            {"BTC-USD": "yahoo"}, now=NOW, cfg=self.cfg)
        self.assertTrue(result["healthy"])
        self.assertEqual(self.state["positions"], {})
        self.assertEqual(self.state["trades"][0]["reason"], "STOP")
        self.assertEqual(self.state["cooldown"]["BTC-USD"], NOW - 9)

    def test_stop_has_priority_when_stop_and_target_hit_in_same_minute(self):
        quote = {"timestamp": NOW - 10, "open": 100.0, "high": 110.0,
                 "low": 90.0, "price": 105.0}
        stop_watcher.check_positions(
            self.state, lambda market, symbol: quote,
            {"BTC-USD": "yahoo"}, now=NOW, cfg=self.cfg)
        self.assertEqual(self.state["trades"][0]["reason"], "STOP")

    def test_target_is_triggered(self):
        quote = {"timestamp": NOW - 10, "open": 104.0, "high": 106.0,
                 "low": 103.0, "price": 105.0}
        stop_watcher.check_positions(
            self.state, lambda market, symbol: quote,
            {"BTC-USD": "yahoo"}, now=NOW, cfg=self.cfg)
        self.assertEqual(self.state["trades"][0]["reason"], "KAR_AL")
        self.assertEqual(self.state["cooldown"]["BTC-USD"], NOW - 9)

    def test_stale_quote_does_not_fake_a_fill_and_marks_watcher_unhealthy(self):
        quote = {"timestamp": NOW - 600, "open": 97.0, "high": 99.0,
                 "low": 96.0, "price": 97.0}
        result = stop_watcher.check_positions(
            self.state, lambda market, symbol: quote,
            {"BTC-USD": "yahoo"}, now=NOW, cfg=self.cfg)
        self.assertFalse(result["healthy"])
        self.assertIn("BTC-USD", self.state["positions"])
        self.assertEqual(self.state["trades"], [])

    def test_exit_uses_market_specific_execution_costs(self):
        quote = {"timestamp": NOW - 10, "open": 97.0, "high": 99.0,
                 "low": 96.0, "price": 97.0}
        stop_watcher.check_positions(
            self.state, lambda market, symbol: quote,
            {"BTC-USD": "stock"}, now=NOW, cfg=self.cfg)
        trade = self.state["trades"][0]
        self.assertAlmostEqual(trade["exit"], 97.0 * (1 - 0.0005), places=7)

    def test_missing_market_mapping_fails_closed(self):
        result = stop_watcher.check_positions(
            self.state, lambda market, symbol: None,
            {}, now=NOW, cfg=self.cfg)
        self.assertFalse(result["healthy"])
        self.assertIn("BTC-USD", self.state["positions"])


if __name__ == "__main__":
    unittest.main()
