"""
OKX V5 REST istemcisi. VARSAYILAN: DEMO hesap (x-simulated-trading: 1).
Gercek hesap icin live.locks() bos donmeli ve unlocked=True verilmelidir; aksi halde istemci olusmaz.
Anahtarlar yalnizca ortam degiskeninden okunur, hicbir yere yazdirilmaz.
"""
import base64
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal

BASE = os.environ.get("OKX_BASE", "https://www.okx.com")


class OkxError(Exception):
    pass


def plain(value):
    """Bilimsel gosterim (2E-8) yerine duz sayi metni."""
    return format(Decimal(str(value)), "f")


def stamp(now):
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(now * 1000) % 1000:03d}Z"


def http(method, url, headers, body):
    request = urllib.request.Request(url, data=body.encode() if body else None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read(1_000_000).decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read(100_000).decode(errors="replace")


class Client:
    def __init__(self, key, secret, passphrase, demo=True, unlocked=False, base=BASE, transport=http, clock=time.time):
        if not (key and secret and passphrase):
            raise OkxError("API anahtari eksik")
        if not demo and not unlocked:
            raise OkxError("Gercek hesap kilitli")
        self.key, self.secret, self.passphrase = key, secret, passphrase
        self.demo, self.base, self.transport, self.clock = demo, base, transport, clock

    @classmethod
    def from_env(cls, env=os.environ, **kwargs):
        return cls(env.get("OKX_API_KEY", ""), env.get("OKX_API_SECRET", ""), env.get("OKX_API_PASSPHRASE", ""), **kwargs)

    def sign(self, ts, method, path, body):
        digest = hmac.new(self.secret.encode(), (ts + method + path + body).encode(), hashlib.sha256).digest()
        return base64.b64encode(digest).decode()

    def request(self, method, path, params=None, body=None):
        if params:
            path += "?" + urllib.parse.urlencode(params)
        payload = json.dumps(body, separators=(",", ":")) if body is not None else ""
        ts = stamp(self.clock())
        headers = {"Content-Type": "application/json", "User-Agent": "MultiTrader-AI/1.0 (paper trading)",
                   "OK-ACCESS-KEY": self.key,
                   "OK-ACCESS-SIGN": self.sign(ts, method, path, payload),
                   "OK-ACCESS-TIMESTAMP": ts, "OK-ACCESS-PASSPHRASE": self.passphrase}
        if self.demo:
            headers["x-simulated-trading"] = "1"
        status, text = self.transport(method, self.base + path, headers, payload)
        try:
            data = json.loads(text)
        except ValueError:
            hint = " ".join(text.replace("<", " <").split())[:120]
            raise OkxError(f"{path}: gecersiz yanit (HTTP {status}) {hint}") from None
        if data.get("code") != "0":
            detail = (data.get("data") or [{}])[0].get("sMsg", "") if data.get("data") else ""
            raise OkxError(f"{path}: {data.get('code')} {data.get('msg', '')} {detail}".strip())
        rows = data.get("data", [])
        for row in rows:
            if isinstance(row, dict) and row.get("sCode") not in (None, "0"):
                raise OkxError(f"{path}: {row.get('sCode')} {row.get('sMsg', '')}")
        return rows

    # ---- okuma ----
    def instrument(self, inst):
        return self.request("GET", "/api/v5/public/instruments", {"instType": "SPOT", "instId": inst})[0]

    def ticker(self, inst):
        return float(self.request("GET", "/api/v5/market/ticker", {"instId": inst})[0]["last"])

    def available(self, ccy):
        rows = self.request("GET", "/api/v5/account/balance", {"ccy": ccy})
        for detail in rows[0].get("details", []) if rows else []:
            if detail.get("ccy") == ccy:
                return float(detail.get("availBal") or 0)
        return 0.0

    def total(self, ccy):
        """Toplam bakiye (stop emriyle kilitlenen kisim dahil)."""
        rows = self.request("GET", "/api/v5/account/balance", {"ccy": ccy})
        for detail in rows[0].get("details", []) if rows else []:
            if detail.get("ccy") == ccy:
                cash = detail.get("cashBal")
                if cash not in (None, ""):
                    return float(cash)
                return float(detail.get("availBal") or 0) + float(detail.get("frozenBal") or 0)
        return 0.0

    def order(self, inst, cl_ord_id):
        rows = self.request("GET", "/api/v5/trade/order", {"instId": inst, "clOrdId": cl_ord_id})
        return rows[0] if rows else None

    def pending_stops(self, inst=None):
        params = {"ordType": "conditional"}
        if inst:
            params["instId"] = inst
        return self.request("GET", "/api/v5/trade/orders-algo-pending", params)

    # ---- emir ----
    def market(self, inst, side, size, cl_ord_id):
        body = {"instId": inst, "tdMode": "cash", "side": side, "ordType": "market",
                "sz": plain(size), "tgtCcy": "base_ccy", "clOrdId": cl_ord_id}
        return self.request("POST", "/api/v5/trade/order", body=body)[0]

    def stop(self, inst, size, trigger, cl_id):
        body = {"instId": inst, "tdMode": "cash", "side": "sell", "ordType": "conditional", "sz": plain(size),
                "slTriggerPx": plain(trigger), "slOrdPx": "-1", "slTriggerPxType": "last", "algoClOrdId": cl_id}
        return self.request("POST", "/api/v5/trade/order-algo", body=body)[0]

    def cancel_stop(self, inst, algo_id):
        return self.request("POST", "/api/v5/trade/cancel-algos", body=[{"algoId": algo_id, "instId": inst}])
