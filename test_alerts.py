import unittest
from unittest import mock

import alerts
import broker

NOW = 1_750_000_000
SYMBOLS = (("yahoo", "BTC-USD"), ("stock", "AAPL"))


class Tests(unittest.TestCase):
    def test_halt_reported_once(self):
        s = broker.new_state()
        s["halted"] = True
        self.assertEqual(len(alerts.warnings(s, {}, SYMBOLS, NOW)), 1)
        self.assertEqual(alerts.warnings(s, {}, SYMBOLS, NOW), [])

    def test_missing_data_for_open_position(self):
        s = broker.new_state()
        s["positions"] = {"BTC-USD": {}, "AAPL": {}}
        weekend = {"BTC-USD": NOW - 3600, "AAPL": NOW - 2 * 86400}
        self.assertEqual(alerts.warnings(s, weekend, SYMBOLS, NOW), [])
        found = alerts.warnings(s, {"AAPL": NOW}, SYMBOLS, NOW)
        self.assertIn("BTC-USD", found[0])
        self.assertEqual(alerts.warnings(s, {"AAPL": NOW}, SYMBOLS, NOW), [])

    def test_daily_early_warning_is_sent_once_per_day(self):
        s = broker.new_state()
        s["day_start"] = 1000.0
        s["last_equity"] = 984.0
        found = alerts.warnings(s, {}, SYMBOLS, NOW)
        self.assertTrue(any("gunluk kayip" in item for item in found))
        self.assertEqual(alerts.warnings(s, {}, SYMBOLS, NOW), [])

    def test_total_drawdown_early_warning_is_sent_once(self):
        s = broker.new_state()
        s["day_start"] = 1000.0
        s["last_equity"] = 960.0
        found = alerts.warnings(s, {}, SYMBOLS, NOW)
        self.assertTrue(any("zirveden dusus" in item for item in found))
        self.assertEqual(alerts.warnings(s, {}, SYMBOLS, NOW), [])

    def test_crash_is_reported_and_still_fails(self):
        def broken():
            raise SystemExit("veri yok")
        with mock.patch("tracker.send") as send:
            with self.assertRaises(SystemExit):
                alerts.run("Deneme", broken)
        self.assertIn("veri yok", send.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
