"""Regression tests for symmetric H4 gold breakout regime filters."""
import unittest
from unittest.mock import patch

import strategy


def sample_candles(last_close):
    bars = [(i, 100.0, 110.0, 90.0, 100.0) for i in range(220)]
    bars[-1] = (219, last_close, last_close + 1, last_close - 1, last_close)
    return bars


class BreakoutRegimeTests(unittest.TestCase):
    def signal(self, close, ema200, ema50, strength, volatility=2.0):
        with patch.object(strategy, "ema", side_effect=lambda values, period: ema200 if period == 200 else ema50), \
             patch.object(strategy, "rsi", return_value=strength), \
             patch.object(strategy, "atr", return_value=volatility):
            return strategy.analyze(sample_candles(close), "breakout")

    def test_buy_requires_bullish_regime_and_momentum(self):
        self.assertEqual(self.signal(111, 100, 101, 60)["action"], "BUY")

    def test_sell_requires_bearish_regime_and_momentum(self):
        self.assertEqual(self.signal(89, 100, 99, 40)["action"], "SELL")

    def test_no_sell_signal_inside_bullish_regime(self):
        self.assertEqual(self.signal(89, 100, 101, 40)["action"], "HOLD")

    def test_no_buy_signal_inside_bearish_regime(self):
        self.assertEqual(self.signal(111, 100, 99, 60)["action"], "HOLD")

    def test_rejects_late_breakout_more_than_point_75_atr(self):
        self.assertEqual(self.signal(112, 100, 101, 60)["action"], "HOLD")

    def test_rejects_overbought_or_oversold_chase(self):
        self.assertEqual(self.signal(111, 100, 101, 75)["action"], "HOLD")
        self.assertEqual(self.signal(89, 100, 99, 25)["action"], "HOLD")

    def test_rejects_zero_atr(self):
        self.assertEqual(self.signal(111, 100, 101, 60, volatility=0)["action"], "HOLD")

    def test_requires_220_closed_candles(self):
        self.assertEqual(strategy.analyze(sample_candles(111)[:-1], "breakout")["action"], "HOLD")


if __name__ == "__main__":
    unittest.main()
