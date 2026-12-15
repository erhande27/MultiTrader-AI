import unittest

import market_data


class ClosedCandleTests(unittest.TestCase):
    def test_excludes_current_incomplete_hour(self):
        rows = [
            (3600, 10.0, 11.0, 9.0, 10.5),
            (7200, 10.5, 12.0, 10.0, 11.5),
            (10800, 11.5, 12.0, 11.0, 11.8),
        ]
        self.assertEqual(
            market_data.closed_candles(rows, now=10800 + 3599),
            rows[:2],
        )

    def test_keeps_candle_once_full_interval_has_elapsed(self):
        rows = [(3600, 10.0, 11.0, 9.0, 10.5)]
        self.assertEqual(
            market_data.closed_candles(rows, now=7200),
            rows,
        )

    def test_empty_input(self):
        self.assertEqual(market_data.closed_candles([], now=9999), [])


if __name__ == "__main__":
    unittest.main()
