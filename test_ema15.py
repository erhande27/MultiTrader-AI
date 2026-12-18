import math
import unittest

import ema15
from config import CONFIG, for_market

CFG = for_market(CONFIG, "gold")


def make(closes):
    rows, prev = [], closes[0]
    for i, c in enumerate(closes):
        rows.append((1_700_000_000 + i * 900, prev, max(prev, c) * 1.001, min(prev, c) * 0.999, c))
        prev = c
    return rows


# yukselen trend + dalgalanma: sinyal uretir
WAVE = [100 + i * 0.05 + 3 * math.sin(i / 6) for i in range(1200)]


class Tests(unittest.TestCase):
    def test_ema_scanner_is_gold_only(self):
        self.assertEqual(ema15.SYMBOLS, ("XAUUSD=X",))

    def test_indicator_ranges(self):
        closes = [c[4] for c in make(WAVE)]
        rsi = [x for x in ema15.rsi_series(closes) if x is not None]
        self.assertTrue(all(0 <= x <= 100 for x in rsi))
        ema = ema15.ema_series(closes, 200)
        self.assertIsNone(ema[198])
        self.assertAlmostEqual(ema[199], sum(closes[:200]) / 200)

    def test_signals_never_see_future(self):
        rows = make(WAVE)
        full = ema15.signals(rows)
        for cut in (400, 700, 1000):
            self.assertEqual(ema15.signals(rows[:cut])[:cut], full[:cut])
        self.assertTrue(any(full))

    def test_signal_needs_both_conditions(self):
        rows = make(WAVE)
        closes = [c[4] for c in rows]
        ema = ema15.ema_series(closes, 200)
        for i, flag in enumerate(ema15.signals(rows)):
            if flag:
                self.assertGreater(closes[i], ema[i])

    def test_falling_market_gives_no_signal(self):
        rows = make([200 - i * 0.1 for i in range(600)])
        self.assertFalse(any(ema15.signals(rows)))

    def test_backtest_runs_and_is_sane(self):
        r = ema15.backtest(make(WAVE), CFG)
        self.assertGreater(r["islem"], 0)
        self.assertLess(r["dusus"], 10)  # %0.5 risk: tek islem kaybi kucuk
        self.assertTrue(math.isfinite(r["getiri"]))

    def test_stop_checked_before_target(self):
        rows = list(make(WAVE))
        i = next(k for k, f in enumerate(ema15.signals(rows)) if f and k >= ema15.WARMUP)
        t, o, h, l, c = rows[i + 1]
        rows[i + 1] = (t, o, o * 1.5, rows[i][3] * 0.5, c)  # ayni mumda hem hedef hem stop
        r = ema15.backtest(rows[:i + 3], CFG)
        self.assertEqual(r["islem"], 1)
        self.assertLess(r["getiri"], 0)  # hedef degil stop sayilir

    def test_atr_stop_variant(self):
        rows = make(WAVE)
        atrs = ema15.atr_series(rows)
        self.assertIsNone(atrs[13])
        self.assertTrue(all(a > 0 for a in atrs[14:]))
        a = ema15.backtest(rows, CFG)
        b = ema15.backtest(rows, CFG, stop_atr=1.5)
        self.assertGreater(b["islem"], 0)
        self.assertTrue(math.isfinite(b["getiri"]))
        self.assertLess(b["dusus"], 10)
        self.assertNotEqual((a["getiri"], a["islem"]), (b["getiri"], b["islem"]))

    def test_hourly_report(self):
        text = ema15.report_hourly({"BTC-USD": make(WAVE), "ETH-USD": make(WAVE)})
        self.assertIn("1 saat", text)
        self.assertIn("1.5 x ATR", text)
        self.assertNotIn("A) stop", text)
        self.assertIn("veri yok", ema15.report_hourly({}))

    def test_report(self):
        text = ema15.report({"BTC-USD": make(WAVE)})
        self.assertIn("EMA200 + RSI", text)
        self.assertIn("SONUC", text)
        self.assertIn("1.5 x ATR", text)
        self.assertIn("veri yok", ema15.report({}))


if __name__ == "__main__":
    unittest.main()
