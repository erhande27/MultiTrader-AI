import csv
import os
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import dukascopy_xauusd_history_check as check


class DukascopyHistoryTests(unittest.TestCase):
    def write_csv(self, rows):
        handle = tempfile.NamedTemporaryFile(mode="w", newline="", delete=False, encoding="utf-8")
        self.addCleanup(lambda: os.path.exists(handle.name) and os.unlink(handle.name))
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "open", "high", "low", "close"])
        writer.writeheader()
        writer.writerows(rows)
        handle.close()
        return handle.name

    def test_loads_closed_candles_and_excludes_forming_bar(self):
        rows = [
            {"timestamp": "1797595200000", "open": "1", "high": "3", "low": "1", "close": "2"},
            {"timestamp": "1797609600000", "open": "2", "high": "3", "low": "1", "close": "2.5"},
        ]
        now = datetime.fromtimestamp(1797610000, tz=timezone.utc)
        candles = check.load_dukascopy_csv(self.write_csv(rows), now=now)
        self.assertEqual(len(candles), 1)

    def test_compare_uses_matching_utc_timestamps(self):
        stamp = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
        biquote = [{
            "openTime": "2026-01-01T00:00:00Z",
            "open": 1, "high": 3, "low": 1, "close": 2, "isOpen": False,
        }]
        result = check.compare_closes({stamp: 2.25}, biquote)
        self.assertEqual(result["overlap"], 1)
        self.assertEqual(result["mean_abs_diff"], 0.25)

    def test_no_common_timestamps_reports_zero(self):
        result = check.compare_closes({}, [])
        self.assertEqual(result["overlap"], 0)


if __name__ == "__main__":
    unittest.main()
