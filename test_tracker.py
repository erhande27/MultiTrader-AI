import unittest
import json
from unittest import mock
from datetime import date, timedelta

import tracker


def rows(count, step):
    first = date(2026, 12, 5) - timedelta(days=299)
    return [((first + timedelta(i)).isoformat(), 100 * step ** i) for i in range(count)]


class Tests(unittest.TestCase):
    def test_nothing_before_start(self):
        r = tracker.replay(rows(300, 1.001), 100)
        self.assertEqual((r["bot"], r["hold"], r["trades"]), (100, 100, 0))

    def test_uptrend_buys_once(self):
        r = tracker.replay(rows(340, 1.001), 100)
        self.assertEqual(r["trades"], 1)
        self.assertAlmostEqual(r["bot"], r["hold"])
        self.assertGreater(r["bot"], 103)

    def test_downtrend_stays_cash(self):
        r = tracker.replay(rows(340, 0.999), 100)
        self.assertEqual(r["bot"], 100)
        self.assertLess(r["hold"], 97)

    def test_report(self):
        self.assertAlmostEqual(sum(tracker.WEIGHTS.values()), 1)
        self.assertIn("1000.00", tracker.report({s: rows(300, 1.001) for s in tracker.WEIGHTS}))

    def test_send_requires_telegram_api_success(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "ok": True, "result": {"message_id": 123}
        }).encode()
        with mock.patch.dict("os.environ", {
            "TELEGRAM_TOKEN": "test-token", "TELEGRAM_CHAT_ID": "123"
        }), mock.patch("tracker.urllib.request.urlopen", return_value=response) as send:
            tracker.send("test")
        self.assertTrue(send.called)

    def test_send_rejects_api_ok_false(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({
            "ok": False, "description": "chat not found"
        }).encode()
        with mock.patch.dict("os.environ", {
            "TELEGRAM_TOKEN": "test-token", "TELEGRAM_CHAT_ID": "123"
        }), mock.patch("tracker.urllib.request.urlopen", return_value=response):
            with self.assertRaises(SystemExit):
                tracker.send("test")

    def test_notify_only_on_new_change(self):
        base = [r for r in rows(300, 0.999)]
        last = base[-1]
        jump = base[:-1] + [(last[0], last[1] * 2)]
        data = {s: jump for s in tracker.WEIGHTS}
        next_day = (date.fromisoformat(last[0]) + timedelta(1)).isoformat()
        later = (date.fromisoformat(last[0]) + timedelta(2)).isoformat()
        self.assertEqual(len(tracker.changes(data, next_day)), len(tracker.WEIGHTS))
        self.assertEqual(tracker.changes(data, later), [])
        self.assertIsNone(tracker.message(data, later, False))
        self.assertIn("Deneme", tracker.message(data, later, True))


if __name__ == "__main__":
    unittest.main()
