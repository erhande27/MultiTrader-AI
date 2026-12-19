import json
import unittest
from unittest.mock import patch

import biquote_readonly


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class ReadOnlyTests(unittest.TestCase):
    @patch("biquote_readonly.urlopen")
    def test_quote_uses_get_without_demo_key(self, mocked):
        mocked.return_value = FakeResponse({"symbol": "XAUUSD", "bid": 1, "ask": 2})
        result = biquote_readonly.get_json("/api/XAUUSD")
        self.assertEqual(result["symbol"], "XAUUSD")
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.get_header("X-demo-key"))

    @patch("biquote_readonly.urlopen")
    def test_ohlc_uses_get_without_demo_key(self, mocked):
        mocked.return_value = FakeResponse({"symbol": "XAUUSD", "bars": []})
        result = biquote_readonly.get_json(biquote_readonly.OHLC_PATH)
        self.assertEqual(result["bars"], [])
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.get_header("X-demo-key"))

    def test_historical_probe_builds_documented_read_only_date_range(self):
        path = biquote_readonly.historical_ohlc_path("1h")
        self.assertIn("interval=1h", path)
        self.assertIn("limit=1000", path)
        self.assertIn("from=2025-01-01", path)
        self.assertIn("to=", path)

    def test_historical_probe_rejects_unapproved_interval(self):
        with self.assertRaises(ValueError):
            biquote_readonly.historical_ohlc_path("5m")

    def test_open_ohlc_bar_is_excluded_and_closed_bars_are_sorted(self):
        payload = {
            "bars": [
                {"openTime": "2026-01-01T04:00:00Z", "open": 2, "high": 3,
                 "low": 1.5, "close": 2.5, "isOpen": False},
                {"openTime": "2026-01-01T08:00:00Z", "open": 2.5, "high": 3,
                 "low": 2, "close": 2.8, "isOpen": True},
                {"openTime": "2026-01-01T00:00:00Z", "open": 1, "high": 2,
                 "low": 0.8, "close": 1.5, "isOpen": False},
            ]
        }
        result = biquote_readonly.closed_ohlc_bars(payload)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["openTime"], "2026-01-01T00:00:00Z")
        self.assertEqual(result[1]["openTime"], "2026-01-01T04:00:00Z")

    def test_invalid_ohlc_response_is_rejected(self):
        with self.assertRaises(ValueError):
            biquote_readonly.closed_ohlc_bars({"bars": "not-a-list"})

    @patch("biquote_readonly.urlopen")
    def test_account_uses_get_and_demo_key_header(self, mocked):
        mocked.return_value = FakeResponse({"account": {"balance": 10000}})
        result = biquote_readonly.get_json("/api/demo/account", "test-secret")
        self.assertEqual(result["account"]["balance"], 10000)
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.get_header("X-demo-key"), "test-secret")

    def test_write_endpoint_is_rejected_before_network(self):
        with self.assertRaises(ValueError):
            biquote_readonly.get_json("/api/demo/orders", "test-secret")


if __name__ == "__main__":
    unittest.main()
