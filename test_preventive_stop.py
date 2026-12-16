import unittest

import preventive_stop


def candles_from_closes(closes, start=0):
    rows = []
    previous = closes[0]
    for i, close in enumerate(closes):
        opening = previous
        high = max(opening, close) + 0.2
        low = min(opening, close) - 0.2
        rows.append((start + i * 3600, opening, high, low, close))
        previous = close
    return rows


class PreventiveStopTests(unittest.TestCase):
    def setUp(self):
        self.position = {"opened": 0, "entry": 120.0, "stop": 100.0}

    def test_waits_for_enough_post_entry_candles(self):
        rows = candles_from_closes([100 + i * 0.1 for i in range(10)])
        result = preventive_stop.review(self.position, rows, 99.0)
        self.assertFalse(result["should_exit"])
        self.assertEqual(result["votes"], 0)

    def test_ignores_pre_entry_history(self):
        rows = candles_from_closes([120 - i * 0.5 for i in range(30)], start=-30 * 3600)
        result = preventive_stop.review(self.position, rows, 110.0)
        self.assertFalse(result["should_exit"])
        self.assertEqual(result["votes"], 0)

    def test_detects_confirmed_downtrend_before_hard_stop(self):
        rising = [100 + i * 0.5 for i in range(30)]
        falling = [rising[-1] - i * 1.2 for i in range(30)]
        rows = candles_from_closes(rising + falling)
        position = {"opened": rows[30][0], "entry": 115.0, "stop": 75.0}
        result = preventive_stop.review(position, rows, 90.0)
        self.assertTrue(result["should_exit"])
        self.assertEqual(result["reason"], "ONLEYICI_STOP")
        self.assertGreaterEqual(result["votes"], 2)
        self.assertLess(result["price"], position["entry"])
        self.assertGreater(result["price"], position["stop"])

    def test_does_not_exit_healthy_uptrend(self):
        closes = [100 + i * 0.3 for i in range(50)]
        rows = candles_from_closes(closes)
        position = {"opened": rows[0][0], "entry": 100.0, "stop": 80.0}
        result = preventive_stop.review(position, rows, closes[-1])
        self.assertFalse(result["should_exit"])


if __name__ == "__main__":
    unittest.main()
