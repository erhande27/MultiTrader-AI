import unittest

import intraday_lab as lab


def bars(rows):
    return [(570 + 5 * i, (i, *row, 1000)) for i, row in enumerate(rows)]


FLAT = (100, 100.2, 99.8, 100)


def fire_at(index):
    return lambda b, i, ctx: (1, 99.0) if i == index else None


class IntradayLabTest(unittest.TestCase):
    def test_target_is_two_r(self):
        trade = lab.day_trade(bars([FLAT] * 7 + [(100, 103, 99.5, 102)]), fire_at(5), {})
        self.assertEqual(trade, (1, 100, 99.0, 102.0, "HEDEF"))

    def test_stop_beats_target_in_same_bar(self):
        trade = lab.day_trade(bars([FLAT] * 7 + [(100, 103, 98, 102)]), fire_at(5), {})
        self.assertEqual(trade[3:], (99.0, "STOP"))

    def test_no_signal_before_ten(self):
        self.assertIsNone(lab.day_trade(bars([FLAT] * 10), fire_at(4), {}))

    def test_signals_ignore_future_bars(self):
        day = bars([(100 + i % 3, 104 + i % 3, 97, 101 + (i * 7) % 4) for i in range(30)])
        ctx = {"high": 103, "low": 98, "trend": 1}
        for signal in lab.STRATEGIES.values():
            for i in range(29):
                self.assertEqual(signal(day, i, ctx), signal(day[:i + 1], i, ctx))

    def test_sweep_then_gap_goes_long(self):
        day = bars([(100, 101, 97, 99), (99, 100, 98.5, 99.8), (101.5, 103, 101.2, 102.5)])
        self.assertEqual(lab.sweep_fvg(day, 2, {"low": 98, "high": 110}), (1, 97))


if __name__ == "__main__":
    unittest.main()
