import tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

import biquote_h4_demo_trader as trader


class Tests(unittest.TestCase):
    def run_trader(self, action, path, positions=()):
        orders = []
        now = time.time()
        candles = [(int(now) - 14400 - 60, 100, 101, 99, 100)] * 220

        def api(method, url, body=None, auth=True):
            if url == "/api/XAUUSD":
                return {"bid": 99.999, "ask": 100.001, "timestamp": time.time()}
            if url == "/api/demo/account":
                return {"equity": 10000, "freeMargin": 10000, "leverage": 100}
            if url == "/api/demo/positions":
                return list(positions)
            if url.startswith("/api/demo/instruments"):
                return {"minVolume": 0.01, "volumeStep": 0.01, "maxVolume": 100, "contractSize": 100}
            orders.append((url, body))
            return {"position": {"id": 1}}

        signal = {"action": action, "atr": 2.0, "hma": 100.0, "score": 1.0}
        with patch.object(trader, "KEY", "k"), patch.object(trader, "api", api), \
             patch.object(trader, "notify"), patch.object(trader, "collect", return_value=220), \
             patch.object(trader, "load_candles", return_value=candles), \
             patch.object(trader, "LAST_ENTRY", path), patch.object(trader.hull, "analyze", return_value=signal):
            trader.main()
        return orders

    def test_levels_once_per_candle(self):
        for action, stop, target in (("BUY", 97, 109),):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "last.json"
                body = self.run_trader(action, path)[0][1]
                self.assertAlmostEqual(body["stopLoss"], stop, delta=.02)
                self.assertAlmostEqual(body["takeProfit"], target, delta=.02)
                self.assertEqual(self.run_trader(action, path), [])

    def test_no_short(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_trader("SELL", Path(d) / "l.json"), [])

    def test_opposite_signal_does_not_close(self):
        with tempfile.TemporaryDirectory() as d:
            held = [{"symbol": "XAUUSD", "side": "buy", "id": 7}]
            self.assertEqual(self.run_trader("SELL", Path(d) / "l.json", held), [])


if __name__ == "__main__":
    unittest.main()
