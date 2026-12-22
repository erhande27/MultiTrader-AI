import unittest
from dataclasses import replace
from unittest.mock import patch

import bot
import broker
import hull
import market_data
import paper

NOW = 1_750_000_000 // 14400 * 14400 + 60
CFG = replace(paper.CFG, symbols=(("gold", "X"),), stop_file="yok-boyle-dosya")


def hourly(count=1200):
    """Son mumu NOW'dan hemen once kapanan duz seri."""
    return [(NOW - 60 - (count - i) * 3600, 100.0, 101.0, 99.0, 100.0) for i in range(count)]


def run(state, rows, action, line=100.0, now=NOW):
    signal = {"action": action, "atr": 2.0, "score": 1.0, "hma": line}
    with patch("bot.strategy.analyze", return_value=signal):
        bot.run_once(state, lambda m, s: rows, now, CFG)


class Tests(unittest.TestCase):
    def test_hma_of_straight_line(self):
        # dogrusal seride HMA fiyati yakindan izler
        self.assertAlmostEqual(hull.hma([float(i) for i in range(100)]), 99, delta=1)
        self.assertAlmostEqual(hull.hma([5.0] * 50), 5.0)

    def test_signals_match_the_rules(self):
        seen = set()
        for seed in range(4):
            rows = market_data.demo(seed, 400, NOW)
            for end in range(100, 400):
                part = rows[:end]
                signal = hull.analyze(part)
                closes = [c[4] for c in part]
                rsi = [hull.strategy.rsi(closes[:i]) for i in range(end - 14, end + 1)]
                above, before = rsi[-1] - sum(rsi[1:]) / 14, rsi[-2] - sum(rsi[:-1]) / 14
                up = before <= 0 < above and closes[-1] > signal["hma"]
                down = before >= 0 > above and closes[-1] < signal["hma"]
                self.assertEqual(signal["action"], "BUY" if up else "SELL" if down else "HOLD")
                seen.add(signal["action"])
        self.assertEqual(seen, {"BUY", "SELL", "HOLD"})

    def test_long_and_short_levels(self):
        for action, side, way in (("BUY", "long", 1), ("SELL", "short", -1)):
            state = broker.new_state(CFG)
            run(state, hourly(), action)
            p = state["positions"]["X"]
            self.assertEqual(p["side"], side)
            self.assertAlmostEqual(p["stop"], 100 - way * 1.5 * 2)
            self.assertAlmostEqual(p["target"], 100 + way * 3 * 3)

    def test_exits_and_pnl(self):
        for action, price, reason in (("BUY", 110, "KAR_AL"), ("BUY", 97, "STOP"),
                                      ("SELL", 90, "KAR_AL"), ("SELL", 103, "STOP")):
            state, rows = broker.new_state(CFG), hourly()
            run(state, rows, action)
            t = rows[-1][0] + 3600
            rows = rows + [(t, 100.0, max(100, price), min(100, price), float(price))]
            run(state, rows, "HOLD", now=t + 3600)
            trade = state["trades"][0]
            self.assertEqual(trade["reason"], reason)
            self.assertEqual(trade["pnl"] > 0, reason == "KAR_AL")
            self.assertAlmostEqual(state["cash"], 1000 + trade["pnl"])
            self.assertGreaterEqual(trade["pnl"], -5.000001)  # islem riski en fazla %0.5

    def test_opposite_signal_does_not_close(self):
        state, rows = broker.new_state(CFG), hourly()
        run(state, rows, "BUY")
        later = rows + [(rows[-1][0] + 3600 * i, 100.0, 101.0, 99.0, 100.0) for i in range(1, 9)]
        run(state, later, "SELL", now=NOW + 8 * 3600)
        self.assertEqual(state["positions"]["X"]["side"], "long")
        self.assertEqual(state["trades"], [])


if __name__ == "__main__":
    unittest.main()
