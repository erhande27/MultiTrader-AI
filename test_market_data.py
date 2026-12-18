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

    def test_resample_accepts_session_offset_hourly_candles(self):
        # Equity-market hourly candles can begin at :30 UTC, not :00 UTC.
        rows = [
            (1800, 10.0, 11.0, 9.0, 10.5),
            (5400, 10.5, 12.0, 10.0, 11.5),
            (9000, 11.5, 12.0, 11.0, 11.8),
            (12600, 11.8, 13.0, 11.5, 12.5),
        ]
        self.assertEqual(
            market_data.resample(rows, 14400),
            [(1800, 10.0, 13.0, 9.0, 12.5)],
        )

    def test_resample_resets_after_session_gap(self):
        rows = [
            (1800, 10.0, 11.0, 9.0, 10.5),
            (5400, 10.5, 12.0, 10.0, 11.5),
            (9000, 11.5, 12.0, 11.0, 11.8),
            (12600, 11.8, 13.0, 11.5, 12.5),
            # Next session starts after a long market closure.
            (90000, 12.5, 13.0, 12.0, 12.8),
            (93600, 12.8, 13.5, 12.5, 13.2),
            (97200, 13.2, 14.0, 13.0, 13.8),
            (100800, 13.8, 14.5, 13.5, 14.2),
        ]
        self.assertEqual(
            market_data.resample(rows, 14400),
            [
                (1800, 10.0, 13.0, 9.0, 12.5),
                (90000, 12.5, 14.5, 12.0, 14.2),
            ],
        )

    def test_resample_rejects_internal_missing_hour(self):
        rows = [
            (0, 10.0, 11.0, 9.0, 10.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            # 7200 is missing; 10800 must not make this look complete.
            (10800, 11.8, 13.0, 11.5, 12.5),
        ]
        self.assertEqual(market_data.resample(rows, 14400), [])

    def test_resample_rejects_duplicate_hour(self):
        rows = [
            (0, 10.0, 11.0, 9.0, 10.5),
            (3600, 10.5, 12.0, 10.0, 11.5),
            (3600, 11.5, 12.0, 11.0, 11.8),
            (10800, 11.8, 13.0, 11.5, 12.5),
        ]
        self.assertEqual(market_data.resample(rows, 14400), [])

    def test_resample_rejects_non_hour_multiple(self):
        with self.assertRaises(ValueError):
            market_data.resample([], 5400)


if __name__ == "__main__":
    unittest.main()
