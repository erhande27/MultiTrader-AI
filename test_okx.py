import base64
import hashlib
import hmac
import json
import os
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

import executor
import okx


class FakeOkx:
    """Basit sahte borsa: transport olarak kullanilir."""
    def __init__(self, price=100.0, fail_stop=False, partial=False):
        self.price, self.fail_stop = price, fail_stop
        self.coins, self.orders, self.algos, self.seen = {"BTC": 0.0, "ETH": 0.0, "SOL": 0.0}, {}, {}, []

    def reply(self, data=None, code="0", msg=""):
        return 200, json.dumps({"code": code, "msg": msg, "data": data or []})

    def __call__(self, method, url, headers, body):
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        data = json.loads(body) if body else None
        self.seen.append((method, u.path, headers))
        if u.path.endswith("/instruments"):
            return self.reply([{"lotSz": "0.0001", "minSz": "0.0001", "tickSz": "0.1"}])
        if u.path.endswith("/ticker"):
            return self.reply([{"last": str(self.price)}])
        if u.path.endswith("/account/balance"):
            details = []
            for coin, amount in self.coins.items():
                frozen = sum(float(a["sz"]) for a in self.algos.values() if a["instId"].startswith(coin))
                details.append({"ccy": coin, "availBal": str(amount - frozen), "cashBal": str(amount),
                                "frozenBal": str(frozen)})
            details.append({"ccy": "USDT", "availBal": "5000", "cashBal": "5000", "frozenBal": "0"})
            return self.reply([{"details": details}])
        if u.path == "/api/v5/trade/order" and method == "POST":
            sz = float(data["sz"])
            coin = data["instId"].split("-")[0]
            fee = -sz * 0.001 if data["side"] == "buy" else 0
            self.coins[coin] += sz + fee if data["side"] == "buy" else -sz
            self.orders[data["clOrdId"]] = {"state": "filled", "accFillSz": str(sz), "fee": str(fee),
                                            "feeCcy": "BTC", "avgPx": str(self.price), "side": data["side"]}
            return self.reply([{"sCode": "0", "ordId": "1"}])
        if u.path == "/api/v5/trade/order":
            return self.reply([self.orders[q["clOrdId"]]])
        if u.path.endswith("/order-algo"):
            if self.fail_stop:
                return self.reply([{"sCode": "51000", "sMsg": "hata"}], code="1")
            algo_id = f"A{len(self.algos) + 1}"
            self.algos[algo_id] = data
            return self.reply([{"sCode": "0", "algoId": algo_id}])
        if u.path.endswith("/orders-algo-pending"):
            return self.reply([{"algoId": k, "algoClOrdId": v.get("algoClOrdId", "")} for k, v in self.algos.items()
                               if not q.get("instId") or v["instId"] == q["instId"]])
        if u.path.endswith("/cancel-algos"):
            for item in data:
                self.algos.pop(item["algoId"], None)
            return self.reply([{"sCode": "0"}])
        return self.reply(code="50000", msg="bilinmeyen")


def client(fake, **kw):
    return okx.Client("k", "s", "p", transport=fake, clock=lambda: 1_750_000_000.5, **kw)


class Tests(unittest.TestCase):
    def setUp(self):
        self.none = os.path.join(tempfile.mkdtemp(), "STOP")

    def test_demo_header_and_signature(self):
        fake = FakeOkx()
        c = client(fake)
        c.ticker("BTC-USDT")
        headers = fake.seen[0][2]
        self.assertEqual(headers["x-simulated-trading"], "1")
        ts = headers["OK-ACCESS-TIMESTAMP"]
        expected = base64.b64encode(hmac.new(b"s", (ts + "GET/api/v5/market/ticker?instId=BTC-USDT").encode(),
                                             hashlib.sha256).digest()).decode()
        self.assertEqual(headers["OK-ACCESS-SIGN"], expected)

    def test_live_client_is_locked(self):
        with self.assertRaises(okx.OkxError):
            client(FakeOkx(), demo=False)
        with self.assertRaises(okx.OkxError):
            okx.Client.from_env({})

    def test_buy_places_exchange_stop(self):
        fake = FakeOkx()
        r = executor.buy(client(fake), "BTC-USD", 20, 95.55, 1000, "k1", lambda s: None, self.none)
        self.assertTrue(r["stop_id"])
        self.assertAlmostEqual(r["qty"], 0.1998, places=4)  # komisyon dusuldu
        stop = next(iter(fake.algos.values()))
        self.assertEqual(stop["slTriggerPx"], "95.5")
        self.assertEqual(stop["sz"], "0.1998")

    def test_stop_failure_flattens(self):
        fake = FakeOkx(fail_stop=True)
        with self.assertRaises(executor.ExecError):
            executor.buy(client(fake), "BTC-USD", 20, 95, 1000, "k2", lambda s: None, self.none)
        self.assertLess(fake.coins["BTC"], 0.001)

    def test_guards_block_orders(self):
        c = client(FakeOkx())
        for symbol, usd in (("DOGE-USD", 10), ("BTC-USD", 500), ("BTC-USD", 0)):
            with self.assertRaises(executor.ExecError):
                executor.buy(c, symbol, usd, 90, 1000, "k", lambda s: None, self.none)
        open(self.none, "w").close()
        with self.assertRaises(executor.ExecError):
            executor.buy(c, "BTC-USD", 10, 90, 1000, "k", lambda s: None, self.none)

    def test_sell_cancels_stop_and_sells_all(self):
        fake = FakeOkx()
        c = client(fake)
        executor.buy(c, "BTC-USD", 20, 95, 1000, "k3", lambda s: None, self.none)
        fake.coins["BTC"] += 1.0  # hesapta onceden olan coin
        qty = fake.coins["BTC"] - 1.0
        executor.sell(c, "BTC-USD", qty, "k3", lambda s: None)
        self.assertEqual(fake.algos, {})
        self.assertAlmostEqual(fake.coins["BTC"], 1.0, places=3)  # onceki coine dokunulmadi

    def test_reconcile_with_baseline(self):
        fake = FakeOkx()
        fake.coins["BTC"] = 1.0
        self.assertEqual(executor.reconcile(client(fake), {}, {"BTC-USD": 1.0}), [])
        self.assertTrue(executor.reconcile(client(fake), {}))

    def test_reconcile(self):
        fake = FakeOkx()
        c = client(fake)
        self.assertEqual(executor.reconcile(c, {}), [])
        executor.buy(c, "BTC-USD", 20, 95, 1000, "k4", lambda s: None, self.none)
        held = fake.coins["BTC"]
        self.assertEqual(executor.reconcile(c, {"BTC-USD": held}), [])
        self.assertTrue(executor.reconcile(c, {"BTC-USD": held * 2}))
        fake.algos.clear()
        self.assertIn("YOK", executor.reconcile(c, {"BTC-USD": held})[0])

    def test_error_hides_secrets(self):
        bad = lambda *a: (200, json.dumps({"code": "50111", "msg": "Invalid key", "data": []}))
        c = okx.Client("KEYVALUE", "SECRETVALUE", "PASSVALUE", transport=bad)
        with self.assertRaises(okx.OkxError) as caught:
            c.ticker("BTC-USDT")
        for secret in ("KEYVALUE", "SECRETVALUE", "PASSVALUE"):
            self.assertNotIn(secret, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
