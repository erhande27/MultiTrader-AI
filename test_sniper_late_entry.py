import unittest
from unittest.mock import patch

import sniper_guard


def rising_history(close=105.0):
    rows = []
    for i in range(240):
        price = close - 1.0 + i / 240
        rows.append((i * 3600, price, price + 0.1, price - 0.1, price))
    rows[-1] = (239 * 3600, close, close + 0.1, close - 0.1, close)
    return rows


class SniperLateEntryFilterTests(unittest.TestCase):
    def review(self, close, rsi, market="stock"):
        rows = rising_history(close)
        signal = {"action": "BUY", "atr": 1.0, "score": 1.0}
        with patch("sniper_guard.strategy.analyze", return_value=signal), \
             patch("sniper_guard.strategy.ema", side_effect=[100.0, 99.0]), \
             patch("sniper_guard.strategy.rsi", return_value=rsi):
            return sniper_guard.review(rows, market, None, signal)

    def test_rejects_overheated_rsi(self):
        result = self.review(105.0, 66.0)
        self.assertFalse(result["approved"])
        self.assertIn("RSI cok yuksek", result["reason"])

    def test_rejects_price_too_far_above_ema200(self):
        result = self.review(112.0, 60.0)
        self.assertFalse(result["approved"])
        self.assertIn("EMA200'den", result["reason"])

    def test_allows_moderate_rsi_and_trend_extension(self):
        result = self.review(105.0, 60.0)
        self.assertTrue(result["approved"], result["reason"])
        self.assertLessEqual(result["rsi"], sniper_guard.MAX_ENTRY_RSI)


if __name__ == "__main__":
    unittest.main()
