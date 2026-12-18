import csv
import os
import tempfile
import unittest
from datetime import datetime, timezone

from dukascopy_xauusd_h1_check import load_h1_csv, aggregate_closed_h4


class DukascopyH1Tests(unittest.TestCase):
    def write_csv(self, rows):
        handle = tempfile.NamedTemporaryFile(mode="w", newline="", suffix=".csv", delete=False)
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "open", "high", "low", "close"])
        writer.writeheader()
        writer.writerows(rows)
        handle.close()
        self.addCleanup(lambda: os.path.exists(handle.name) and os.unlink(handle.name))
        return handle.name

    def test_aggregates_four_consecutive_utc_hour_bars(self):
        base = datetime(2026, 1, 1, 0, tzinfo=timezone.utc)
        rows = []
        for i, (o, h, l, c) in enumerate([
            (100, 103, 99, 102), (102, 105, 101, 104),
            (104, 106, 103, 105), (105, 108, 104, 107),
        ]):
            stamp = int(base.timestamp() * 1000) + i * 3600000
            rows.append({"timestamp": stamp, "open": o, "high": h, "low": l, "close": c})
        path = self.write_csv(rows)
        hourly = load_h1_csv(path, now=datetime(2026, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(aggregate_closed_h4(hourly), [(base, 100.0, 108.0, 99.0, 107.0)])

    def test_missing_hour_prevents_partial_h4(self):
        base = datetime(2026, 1, 1, 0, tzinfo=timezone.utc)
        hourly = [(base, 100, 102, 99, 101),
                  (base.replace(hour=1), 101, 103, 100, 102),
                  (base.replace(hour=3), 102, 104, 101, 103)]
        self.assertEqual(aggregate_closed_h4(hourly), [])

    def test_duplicate_timestamp_rejected(self):
        stamp = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        row = {"timestamp": stamp, "open": 100, "high": 102, "low": 99, "close": 101}
        path = self.write_csv([row, row])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_h1_csv(path, now=datetime(2026, 1, 2, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
