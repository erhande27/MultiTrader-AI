import unittest

import gold_watch
from config import CONFIG, for_market

CFG = for_market(CONFIG, "gold")


def candles(n):
    return [(i * 86400, 100 + i, 101 + i, 99 + i, 100.5 + i) for i in range(n)]


def breakout():
    rows = candles(300)
    top = max(r[2] for r in rows[-48:])
    return rows + [(300 * 86400, top - 1, top + 0.6, top - 1.5, top + 0.5)]


class GoldWatchTest(unittest.TestCase):
    def test_signal_is_reported_once_fresh(self):
        rows = breakout()
        _, events = gold_watch.report(rows, CFG, 301 * 86400 + 3600, start=400 * 86400)
        self.assertIn("AL sinyali: sanal giris sonraki acilista", events)

    def test_stale_candle_sends_nothing(self):
        _, events = gold_watch.report(breakout(), CFG, 304 * 86400, start=400 * 86400)
        self.assertEqual(events, [])


class PlanTest(unittest.TestCase):
    def test_size_respects_risk_and_position_cap(self):
        text = gold_watch.plan(candles(300), CFG)
        qty = float(text.split("en fazla ")[1].split()[0])
        price = candles(300)[-1][4]
        self.assertLessEqual(qty * price, 250.1)
        self.assertLessEqual(qty * CFG.atr_stop * 2, 5.01)  # bu veride ATR = 2

if __name__ == "__main__":
    unittest.main()
