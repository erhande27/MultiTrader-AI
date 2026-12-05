import unittest

import broker
import lab
import live


def candles(closes, volume=10.0):
    rows, previous = [], closes[0]
    for i, c in enumerate(closes):
        rows.append((1_700_006_400 + i * 14400, previous, max(previous, c) + .5, min(previous, c) - .5, c, volume))
        previous = c
    return rows


WAVE = [100 + 8 * ((i % 40) / 20 if i % 40 < 20 else 2 - (i % 40) / 20) + i * .01 for i in range(900)]


class Tests(unittest.TestCase):
    def test_indicator_ranges(self):
        rows = candles(WAVE)
        for f in (lab.stochastic, lab.ultimate, lab.mfi):
            self.assertTrue(0 <= f(rows) <= 100)
        self.assertTrue(-100 <= lab.williams(rows) <= 0)
        self.assertGreater(lab.roc(candles(list(range(100, 160)))), 0)
        self.assertIsNone(lab.mfi(candles(WAVE, 0)))
        self.assertIsNone(lab.chaikin(candles(WAVE, 0)))

    def test_grid_stops_in_crash(self):
        rows = candles([100 * .99 ** i for i in range(300)])
        r = lab.run_grid(rows, lab.CFG, 1, 300)
        self.assertLess(r["dusus"], 8)
        self.assertGreater(r["getiri"], -8)

    def test_report_runs_all(self):
        text = lab.report({"X": ("yahoo", candles(WAVE)), "F": ("forex", candles(WAVE, 0))})
        for name in [*lab.STRATEGIES, "grid"]:
            self.assertIn(name, text)
        self.assertIn("SONUC", text)

    def test_live_stays_locked(self):
        s = broker.new_state()
        good = [("x", True)]
        self.assertTrue(live.locks(live.readiness(s, 0), {}))
        self.assertTrue(live.locks(good, {"LIVE_TRADING": live.CONSENT}))  # baglanti yok
        self.assertTrue(live.locks(good, {}, adapter=object()))  # onay yok
        self.assertIsNone(live.ADAPTER)

    def test_order_rules(self):
        ok = ("BTC-USD",)
        self.assertIsNone(live.check_order("BUY", "BTC-USD", 20, 100, 0, ok))
        self.assertTrue(live.check_order("BUY", "BTC-USD", 500, 1000, 0, ok))
        self.assertTrue(live.check_order("SELL", "BTC-USD", 20, 100, 0, ok))
        self.assertTrue(live.check_order("BUY", "DOGE", 5, 100, 0, ok))


if __name__ == "__main__":
    unittest.main()
