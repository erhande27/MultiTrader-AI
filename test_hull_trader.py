import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

import biquote_h4_demo_trader as trader


class Tests(unittest.TestCase):
    def run_trader(self, action, path, positions=(), age=60, equity=10000):
        orders = []
        candles = [(int(time.time()) - 900 - age, 100, 101, 99, 100)] * 150

        def api(method, url, body=None, auth=True):
            if url == "/api/XAUUSD":
                return {"bid": 99.999, "ask": 100.001, "timestamp": time.time()}
            if url == "/api/demo/account":
                return {"equity": equity, "freeMargin": equity, "leverage": 100}
            if url == "/api/demo/positions":
                return list(positions)
            if url.startswith("/api/demo/instruments"):
                return {"minVolume": 0.01, "volumeStep": 0.01, "maxVolume": 100, "contractSize": 100}
            orders.append((url, body))
            return {"position": {"id": 1}}

        signal = {"action": action, "atr": 2.0, "hma": 100.0, "score": 1.0}
        with patch.object(trader, "KEY", "k"), patch.object(trader, "api", api), \
             patch.object(trader, "notify"), patch.object(trader, "fetch_candles", return_value=candles), \
             patch.object(trader, "STATE", path), patch.object(trader.hull, "analyze", return_value=signal):
            trader.main()
        return orders

    def test_both_sides_once_per_candle(self):
        for action, stop, target in (("BUY", 97, 109), ("SELL", 103, 91)):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "s.json"
                body = self.run_trader(action, path)[0][1]
                self.assertEqual(body["side"], action.lower())
                self.assertAlmostEqual(body["stopLoss"], stop, delta=.02)
                self.assertAlmostEqual(body["takeProfit"], target, delta=.02)
                self.assertEqual(self.run_trader(action, path), [])

    def test_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            held = [{"symbol": "XAUUSD", "side": "buy", "id": 7}]
            self.assertEqual(self.run_trader("SELL", path, held), [])
            self.assertEqual(self.run_trader("BUY", path, age=1000), [])
            path.write_text(json.dumps({"day": time.strftime("%Y-%m-%d", time.gmtime()), "day_equity": 10000}))
            self.assertEqual(self.run_trader("BUY", path, equity=9800), [])

    def test_only_closed_candles_oldest_first(self):
        bar = lambda t: {"openTime": t, "open": 1, "high": 2, "low": 0.5, "close": 1.5}
        payload = {"bars": [bar("2026-01-05T10:30:00Z"), bar("2026-01-05T10:00:00Z"),
                            dict(bar("2026-01-05T10:15:00Z"), isOpen=True)]}
        rows = trader.candles_from(payload, 2_000_000_000)
        self.assertEqual([r[0] % 3600 for r in rows], [0, 1800])


if __name__ == "__main__":
    unittest.main()
