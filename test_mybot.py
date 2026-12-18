import unittest
from unittest.mock import patch

import bot
import broker
import lab
import mybot
import panel


def hourly(count=1200):
    rows, price = [], 100.0
    for i in range(count):
        close = price + (0.5 if i % 12 < 8 else -0.5)
        rows.append((1_700_006_400 + i * 3600, price, max(price, close) + 1.5, min(price, close) - 1.5, close, 10.0))
        price = close
    return rows


class Tests(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(mybot.selected("rsi", []), ["rsi"])
        self.assertEqual(mybot.selected("", ["macd"]), ["macd"])
        with self.assertRaises(SystemExit):
            mybot.selected("../x", [])
        with self.assertRaises(SystemExit):
            mybot.selected("rsi", ["macd", "cci", "roc"])

    def test_all_strategies_run_and_restore(self):
        rows = hourly()
        data = {s: rows for _, s in mybot.CFG.symbols}
        original = bot.strategy
        for name in lab.STRATEGIES:
            mybot.step(broker.new_state(mybot.CFG), name, data, rows[-1][0] + 10)
        self.assertIs(bot.strategy, original)

    def test_buys_on_signal(self):
        rows = hourly()
        lab.STRATEGIES["deneme"] = lambda candles: "BUY"
        try:
            state = broker.new_state(mybot.CFG)
            with patch("bot.sniper_guard.review", return_value={"approved": True}), \
                 patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
                 patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
                symbol = mybot.CFG.symbols[0][1]
                events = mybot.step(state, "deneme", {symbol: rows}, rows[-1][0] + 10)
        finally:
            del lab.STRATEGIES["deneme"]
        self.assertTrue(events)
        self.assertIn(symbol, state["positions"])
        self.assertIn(symbol, panel.render([("deneme", state)]))


if __name__ == "__main__":
    unittest.main()
