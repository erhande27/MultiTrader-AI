import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

import biquote_collect_h4 as collector


def bar(timestamp, opening=100, high=105, low=95, close=102, is_open=False):
    return {
        "openTime": timestamp,
        "open": opening,
        "high": high,
        "low": low,
        "close": close,
        "isOpen": is_open,
    }


class CollectorTests(unittest.TestCase):
    def test_normalize_excludes_open_bar_and_sorts_closed_bars(self):
        payload = {
            "symbol": "XAUUSD",
            "bars": [
                bar("2026-01-01T04:00:00Z"),
                bar("2026-01-01T08:00:00Z", is_open=True),
                bar("2026-01-01T00:00:00Z"),
            ],
        }
        result = collector.normalize_closed_bars(payload)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["openTime"], "2026-01-01T00:00:00Z")
        self.assertEqual(result[1]["openTime"], "2026-01-01T04:00:00Z")

    def test_normalize_drops_weekend_flat_placeholder(self):
        result = collector.normalize_closed_bars({
            "symbol": "XAUUSD",
            "bars": [bar("2026-11-07T08:00:00Z", opening=100, high=100, low=100, close=100)],
        })
        self.assertEqual(result, [])

    def test_merge_deduplicates_by_open_time_and_keeps_newest(self):
        old = [bar("2026-01-01T00:00:00Z"), bar("2026-01-01T04:00:00Z")]
        new = [bar("2026-01-01T04:00:00Z", close=103), bar("2026-01-01T08:00:00Z")]
        merged = collector.merge_history(old, new)
        self.assertEqual(len(merged), 3)
        self.assertEqual(merged[1]["close"], 103)

    def test_invalid_price_range_is_rejected(self):
        with self.assertRaises(ValueError):
            collector.normalize_closed_bars({
                "symbol": "XAUUSD",
                "bars": [bar("2026-01-01T00:00:00Z", high=99)],
            })

    @patch("biquote_collect_h4.urlopen")
    def test_fetch_payload_uses_get_and_supports_date_range(self, mocked):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({"symbol": "XAUUSD", "bars": []}).encode()
        mocked.return_value = Response()
        self.assertEqual(collector.fetch_payload(
            start="2026-10-01T00:00:00Z", end="2026-11-01T00:00:00Z"
        )["bars"], [])
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIn("from=2026-10-01T00%3A00%3A00Z", request.full_url)
        self.assertIn("to=2026-11-01T00%3A00%3A00Z", request.full_url)
        self.assertIn("limit=1000", request.full_url)

    def test_collect_persists_and_accumulates_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data" / "history.json"
            payload = {
                "symbol": "XAUUSD",
                "bars": [
                    bar("2026-01-01T00:00:00Z"),
                    bar("2026-01-01T04:00:00Z"),
                ],
            }
            with patch.object(collector, "fetch_payload", return_value=payload), patch.object(collector, "fetch_dukascopy_mid_bars", return_value=[]):
                self.assertEqual(collector.collect(path), 2)
            with patch.object(collector, "fetch_payload", return_value={
                "symbol": "XAUUSD",
                "bars": [bar("2026-01-01T04:00:00Z"), bar("2026-01-01T08:00:00Z")],
            }), patch.object(collector, "fetch_dukascopy_mid_bars", return_value=[]):
                self.assertEqual(collector.collect(path), 3)
            saved = json.loads(path.read_text())
            self.assertEqual(len(saved["bars"]), 3)
            self.assertEqual(saved["price_basis"], "mid")
            self.assertEqual(saved["target_history_bars"], collector.TARGET_HISTORY_BARS)
            previous_updated_at = saved["updated_at"]
            with patch.object(collector, "fetch_payload", return_value={
                "symbol": "XAUUSD",
                "bars": [bar("2026-01-01T08:00:00Z")],
            }), patch.object(collector, "fetch_dukascopy_mid_bars", return_value=[]):
                self.assertEqual(collector.collect(path), 3)
            unchanged = json.loads(path.read_text())
            self.assertEqual(unchanged["updated_at"], previous_updated_at)

    def test_backfill_merges_older_range_and_keeps_history_ordered(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
            current = []
            for index in range(180):
                stamp = now - timedelta(hours=4 * (180 - index))  # newest fixture candle is fully closed
                current.append(bar(stamp.isoformat().replace("+00:00", "Z")))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({
                "symbol": "XAUUSD", "interval": "4h", "provider": "BiQuote",
                "price_basis": "mid", "bars": current,
            }))
            oldest = datetime.fromisoformat(current[0]["openTime"].replace("Z", "+00:00"))
            historical = [
                bar((oldest - timedelta(hours=4 * offset)).isoformat().replace("+00:00", "Z"))
                for offset in range(1, 101)
            ]
            def fake_fetch(start=None, end=None):
                if start is None:
                    return {"symbol": "XAUUSD", "bars": current[-2:]}
                return {"symbol": "XAUUSD", "bars": historical}
            with patch.object(collector, "fetch_payload", side_effect=fake_fetch), patch.object(collector, "fetch_dukascopy_mid_bars", return_value=historical):
                self.assertEqual(collector.collect(path), 280)
            saved = json.loads(path.read_text())
            self.assertEqual(len(saved["bars"]), 280)
            self.assertLess(saved["bars"][0]["openTime"], saved["bars"][100]["openTime"])


if __name__ == "__main__":
    unittest.main()
