import unittest
from unittest.mock import patch

import broker
import paper
import watchdog

NOW = 1_750_000_000
CFG = paper.CFG


def open_position(stop=95.0):
    state = broker.new_state(CFG)
    position = broker.buy(state, "BTC-USD", 100.0, 2.5, NOW - 7200, CFG)
    position["stop"] = stop
    return state


def quote(price, low=None, high=None, timestamp=NOW):
    return {
        "timestamp": timestamp,
        "open": price,
        "high": price if high is None else high,
        "low": price if low is None else low,
        "price": price,
    }


class LiveWatchdogTests(unittest.TestCase):
    def test_watchdog_sends_alerts_and_manual_status_to_telegram(self):
        with patch("watchdog.tracker.send") as send:
            self.assertTrue(watchdog.notify(["STOP BTC-USD"]))
            send.assert_called_once()
            self.assertIn("STOP BTC-USD", send.call_args.args[0])
            send.reset_mock()
            self.assertTrue(watchdog.notify([], manual=True))
            self.assertIn("Acil durum yok", send.call_args.args[0])
            send.reset_mock()
            self.assertFalse(watchdog.notify([]))
            send.assert_not_called()

    def test_scheduled_watchdog_uses_live_quote_for_stop(self):
        state = open_position()
        events, result = watchdog.evaluate_live(
            state, lambda market, symbol: quote(94.0, low=93.0, high=96.0),
            lambda symbol: [], NOW, CFG)
        self.assertTrue(result["healthy"])
        self.assertEqual(state["positions"], {})
        self.assertIn("(STOP)", events[0])

    def test_stale_live_quote_does_not_fake_a_stop_fill(self):
        state = open_position()
        events, result = watchdog.evaluate_live(
            state, lambda market, symbol: quote(94.0, low=93.0, high=96.0,
                                                timestamp=NOW - 300),
            lambda symbol: self.fail("stale quote must not request history"),
            NOW, CFG)
        self.assertFalse(result["healthy"])
        self.assertEqual(events, [])
        self.assertIn("BTC-USD", state["positions"])

    def test_sudden_drop_uses_fresh_quote_and_recent_history(self):
        state = open_position(stop=80.0)
        history = [(NOW - 3600, 100.0, 101.0, 99.0, 100.0)]
        events, result = watchdog.evaluate_live(
            state, lambda market, symbol: quote(95.5),
            lambda symbol: history, NOW, CFG)
        self.assertTrue(result["healthy"])
        self.assertEqual(state["positions"], {})
        self.assertIn("(ANI_DUSUS)", events[0])

    def test_halt_exit_uses_fresh_quote_even_without_history(self):
        state = open_position(stop=80.0)
        state["halted"] = True
        events, result = watchdog.evaluate_live(
            state, lambda market, symbol: quote(99.0),
            lambda symbol: [], NOW, CFG)
        self.assertTrue(result["healthy"])
        self.assertEqual(state["positions"], {})
        self.assertIn("(KILIT_CIKIS)", events[0])


if __name__ == "__main__":
    unittest.main()
