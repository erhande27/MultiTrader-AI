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

    def test_resample_omits_incomplete_trailing_four_hour_candle(self):
        rows = [
            (0, 10.0, 11.0, 9.0, 10.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            (7200, 11.5, 12.0, 11.0, 11.8),
        ]
        self.assertEqual(market_data.resample(rows, 14400), [])

    def test_resample_omits_group_with_missing_middle_hour(self):
        rows = [
            (0, 10.0, 11.0, 9.0, 10.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            # 02:00 candle is missing
            (10800, 11.8, 13.0, 11.5, 12.5),
        ]
        self.assertEqual(market_data.resample(rows, 14400), [])

    def test_resample_rejects_duplicate_hour(self):
        rows = [
            (0, 10.0, 11.0, 9.0, 10.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            (7200, 11.5, 12.0, 11.0, 11.8),
            (10800, 11.8, 13.0, 11.5, 12.5),
        ]
        with self.assertRaises(ValueError):
            market_data.resample(rows, 14400)

    def test_resample_keeps_completed_four_hour_candle(self):
        rows = [
            (0, 10.0, 11.0, 9.0, 10.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            (7200, 11.5, 12.0, 11.0, 11.8),
            (10800, 11.8, 13.0, 11.5, 12.5),
        ]
        self.assertEqual(
            market_data.resample(rows, 14400),
            [(0, 10.0, 13.0, 9.0, 12.5)],
        )

    def test_resample_rejects_non_hour_multiple(self):
        with self.assertRaises(ValueError):
            market_data.resample([], 5400)


if __name__ == "__main__":
    unittest.main()
