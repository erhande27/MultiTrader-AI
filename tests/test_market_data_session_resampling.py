import unittest
from datetime import datetime, timezone

import market_data


class SessionAwareResamplingTests(unittest.TestCase):
    def _row(self, timestamp, price):
        return (timestamp, price, price + 1, price - 1, price + 0.5)

    def test_stock_four_hour_bars_start_at_exchange_session_and_drop_partial_tail(self):
        # 2026-06-01 09:30 New York = 13:30 UTC (EDT).
        start = int(datetime(2026, 6, 1, 13, 30, tzinfo=timezone.utc).timestamp())
        rows = [self._row(start + i * 3600, 100 + i) for i in range(7)]
        result = market_data.resample(rows, 14400, market="stock")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], start)
        self.assertEqual(result[0][1], 100)
        self.assertEqual(result[0][2], 104)
        self.assertEqual(result[0][3], 99)
        self.assertEqual(result[0][4], 103.5)

    def test_stock_session_gap_never_combines_two_sessions(self):
        day1 = int(datetime(2026, 6, 1, 13, 30, tzinfo=timezone.utc).timestamp())
        day2 = int(datetime(2026, 6, 2, 13, 30, tzinfo=timezone.utc).timestamp())
        rows = [self._row(day1 + i * 3600, 100 + i) for i in range(3)]
        rows += [self._row(day2 + i * 3600, 110 + i) for i in range(4)]
        result = market_data.resample(rows, 14400, market="stock")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], day2)

    def test_continuous_market_requires_all_four_hourly_bars(self):
        start = 1_780_000_000
        start -= start % 14400
        complete = [self._row(start + i * 3600, 100 + i) for i in range(4)]
        partial = [self._row(start + 14400 + i * 3600, 110 + i) for i in range(3)]
        result = market_data.resample(complete + partial, 14400, market="crypto")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], start)

    def test_missing_hour_rejects_incomplete_bucket(self):
        start = 1_780_000_000
        start -= start % 14400
        rows = [self._row(start + i * 3600, 100 + i) for i in (0, 1, 3)]
        self.assertEqual(market_data.resample(rows, 14400, market="crypto"), [])


if __name__ == "__main__":
    unittest.main()
