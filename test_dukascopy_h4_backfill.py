import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from dukascopy_h4_backfill import _read_side


class DukascopyBackfillTests(unittest.TestCase):
    def write_csv(self, rows):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "bars.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["timestamp", "open", "high", "low", "close", "volume"])
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_reads_utc_aligned_h4_prices(self):
        stamp = int(datetime(2026, 11, 9, 8, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{"timestamp": stamp, "open": "4000", "high": "4020",
                 "low": "3990", "close": "4010", "volume": "1"}]
        parsed = _read_side(self.write_csv(rows))
        self.assertEqual(parsed[datetime(2026, 11, 9, 8, tzinfo=timezone.utc)]["close"], 4010)

    def test_rejects_non_h4_aligned_timestamp(self):
        stamp = int(datetime(2026, 11, 9, 9, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [{"timestamp": stamp, "open": "4000", "high": "4020",
                 "low": "3990", "close": "4010", "volume": "1"}]
        with self.assertRaises(ValueError):
            _read_side(self.write_csv(rows))


if __name__ == "__main__":
    unittest.main()
