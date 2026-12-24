import unittest
from datetime import datetime, timedelta

import orb_vwap
from config import CONFIG, for_market

CFG = for_market(CONFIG, "stock")


def day(number, rows, volume=1000):
    """rows: (o, h, l, c) listesi, 09:30'dan 5'er dakika."""
    start = datetime(2026, 3, 2, 9, 30, tzinfo=orb_vwap.NY) + timedelta(days=number)
    return [((start + timedelta(minutes=5 * i)).timestamp(), *row, volume) for i, row in enumerate(rows)]


UP = [(100, 101, 99, 100.5), (100.5, 102, 100.4, 101.8), (101.8, 103, 101.5, 102.5)]


def history():
    return [c for n in range(14) for c in day(n, [(100, 101, 99, 100)])]


class OrbVwapTest(unittest.TestCase):
    def test_entry_is_next_open_after_breakout(self):
        side, entry, stop, leave, reason = orb_vwap.day_trade([(570 + 5 * i, c) for i, c in enumerate(day(0, UP))])
        self.assertEqual((side, entry, stop, leave, reason), (1, 101.8, 99, 102.5, "GUN_SONU"))

    def test_stop_beats_later_gain(self):
        rows = UP[:2] + [(101.8, 110, 98, 109)]
        trade = orb_vwap.day_trade([(570 + 5 * i, c) for i, c in enumerate(day(0, rows))])
        self.assertEqual(trade[3:], (99, "STOP"))

    def test_needs_volume_history_and_high_relative_volume(self):
        self.assertEqual(orb_vwap.backtest(day(0, UP, 5000), CFG), [])
        self.assertEqual(orb_vwap.backtest(history() + day(14, UP), CFG), [])
        self.assertEqual(len(orb_vwap.backtest(history() + day(14, UP, 2000), CFG)), 1)

    def test_risk_is_capped(self):
        rows = UP[:2] + [(101.8, 101.9, 98, 98.5)]
        trade = orb_vwap.backtest(history() + day(14, rows, 2000), CFG)[0]
        self.assertLess(trade["pnl"], 0)
        self.assertLessEqual(-trade["pnl"], CFG.starting_capital * CFG.risk_per_trade * 1.1)

    def test_summary_of_no_trades(self):
        self.assertEqual(orb_vwap.summary([], 1000)["islem"], 0)


if __name__ == "__main__":
    unittest.main()
