import unittest

import broker
import watchdog
from config import CONFIG

NOW = 1_750_000_000 // 3600 * 3600 + 600
CFG = CONFIG


def state_with_position(stop=95.0):
    s = broker.new_state(CFG)
    p = broker.buy(s, "BTC-USD", 100, 2.5, NOW - 7200, CFG)
    p["opened"], p["stop"] = NOW - 7200, stop
    return s


def candles(close, high=101, age=0):
    return [(NOW - 3600 * 3, 100, 101, 99, 100), (NOW - 3600 + age * -1, 100, high, min(close, 99), close)]


class Tests(unittest.TestCase):
    def run_it(self, s, rows, halt=False):
        s["halted"] = halt
        return watchdog.evaluate(s, lambda sym: rows, NOW, CFG)

    def test_stop(self):
        s = state_with_position()
        self.assertIn("ACIL_STOP", self.run_it(s, candles(94, 100))[0])
        self.assertEqual(s["positions"], {})

    def test_sudden_drop(self):
        s = state_with_position(stop=80)
        self.assertIn("ANI_DUSUS", self.run_it(s, candles(95.5, 101))[0])

    def test_normal_move_is_left_alone(self):
        s = state_with_position()
        self.assertEqual(self.run_it(s, candles(99, 101)), [])
        self.assertIn("BTC-USD", s["positions"])

    def test_stale_data_is_ignored(self):
        s = state_with_position()
        old = [(NOW - 10 * 3600, 100, 100, 50, 50)]
        self.assertEqual(self.run_it(s, old), [])
        self.assertIn("BTC-USD", s["positions"])

    def test_halt_closes(self):
        s = state_with_position()
        self.assertIn("KILIT_CIKIS", self.run_it(s, candles(100, 100), halt=True)[0])

    def test_halt_can_be_disabled(self):
        s = state_with_position()
        s["halted"] = True
        self.assertEqual(watchdog.evaluate(s, lambda x: candles(100, 100), NOW, CFG, close_on_halt=False), [])

    def test_no_position_no_fetch(self):
        s = broker.new_state(CFG)
        def boom(_):
            raise AssertionError("veri istenmemeli")
        self.assertEqual(watchdog.evaluate(s, boom, NOW, CFG), [])


if __name__ == "__main__":
    unittest.main()
