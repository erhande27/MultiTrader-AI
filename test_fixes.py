import unittest
from unittest.mock import patch
from dataclasses import replace

import bot
import broker
import paper

H = 14400
BASE = 1_749_988_800


def cfg_for(market):
    # Bu testlerin bekledigi stop 100 - (1.5 x ATR) = 98.5.
    # Uretim stratejisinin 2.5 ATR ayarini degistirmeden test fiksturunu sabitle.
    return replace(paper.CFG, symbols=((market, "X"),), stop_file="yok-boyle-dosya",
                   atr_stop=1.5)


def flat(price=100.0, count=300):
    return [(BASE - (count - i) * H, price, price * 1.005, price * .995, price) for i in range(count)]


def opened(cfg, forming):
    """Olusmakta olan mum sirasinda alim yapilmis bir pozisyon."""
    state = broker.new_state(cfg)
    p = broker.buy(state, "X", 100, 1, BASE - H, cfg)
    p["opened"] = p["checked"] = BASE
    p["seen_high"], p["seen_low"] = forming[2], forming[3]
    p["ref"] = [BASE - H, 100.0]
    return state


class Tests(unittest.TestCase):
    def run_with(self, state, rows, now, cfg):
        bot.run_once(state, lambda m, s: rows, now, cfg)

    def test_stop_inside_entry_candle(self):
        cfg = cfg_for("yahoo")
        state = opened(cfg, (BASE, 100, 100.5, 99.5, 100))
        rows = flat() + [(BASE, 100, 100.5, 90, 100), (BASE + H, 100, 100.5, 99.5, 100)]
        self.run_with(state, rows, BASE + H + 10, cfg)
        self.assertEqual(state["trades"][0]["reason"], "STOP")
        self.assertAlmostEqual(state["trades"][0]["exit"], 98.5 * (1 - .0005))

    def test_late_exit_uses_worse_current_price(self):
        cfg = cfg_for("yahoo")
        state = opened(cfg, (BASE, 100, 100.5, 99.5, 100))
        rows = flat() + [(BASE, 100, 100.5, 90, 95), (BASE + H, 95, 95.5, 94, 95)]
        self.run_with(state, rows, BASE + H + 10, cfg)
        self.assertAlmostEqual(state["trades"][0]["exit"], 95 * (1 - .0005))

    def test_dip_before_entry_is_ignored(self):
        cfg = cfg_for("yahoo")
        state = opened(cfg, (BASE, 100, 100.5, 90, 100))
        self.run_with(state, flat() + [(BASE, 100, 100.5, 90, 100)], BASE + 100, cfg)
        self.assertIn("X", state["positions"])

    def test_split_is_not_a_crash(self):
        cfg = cfg_for("stock")
        state = opened(cfg, (BASE, 100, 100.5, 99.5, 100))
        before = broker.equity(state)
        rows = flat(10.0) + [(BASE, 10, 10.05, 9.95, 10)]
        self.run_with(state, rows, BASE + 100, cfg)
        self.assertIn("X", state["positions"])
        self.assertFalse(state["halted"])
        self.assertAlmostEqual(broker.equity(state), before, places=6)
        self.assertAlmostEqual(state["positions"]["X"]["stop"], 9.85)

    def test_real_crash_still_sells(self):
        cfg = cfg_for("stock")
        state = opened(cfg, (BASE, 100, 100.5, 99.5, 100))
        self.run_with(state, flat() + [(BASE, 100, 100.5, 80, 80)], BASE + 100, cfg)
        self.assertEqual(state["trades"][0]["reason"], "STOP")

    def test_new_position_records_reference(self):
        from test_bot import NOW, rising
        cfg = replace(cfg_for("yahoo"), strategy="ema", timeframe_seconds=3600)
        state = broker.new_state(cfg)
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \\
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \\
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            bot.run_once(state, lambda m, s: rising(), NOW, cfg)
        self.assertIn("X", state["positions"])
        self.assertTrue({"ref", "seen_low", "seen_high"} <= set(state["positions"]["X"]))


if __name__ == "__main__":
    unittest.main()
