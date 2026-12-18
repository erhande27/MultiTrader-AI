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
