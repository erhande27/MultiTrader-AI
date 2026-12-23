"""BiQuote DEMO: 0.01 lot alis + stop/hedef kaydi dogrulanir, sonra kapatilir. Yalnizca sanal hesap."""
import json
import os
import time
from urllib.request import Request, urlopen

import hull
import tracker
from biquote_collect_h4 import DEFAULT_PATH
from biquote_h4_eval import load_candles

KEY = os.environ["BIQUOTE_DEMO_KEY"].strip()


def api(method, path, body=None):
    headers = {"Accept": "application/json", "X-Demo-Key": KEY}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    with urlopen(Request("https://biquote.io" + path, data=data, headers=headers, method=method), timeout=25) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def positions():
    p = api("GET", "/api/demo/positions")
    return [x for x in (p if isinstance(p, list) else p.get("positions", [])) if x.get("symbol") == "XAUUSD"]


def main():
    if positions():
        raise SystemExit("SONUC acik XAUUSD pozisyonu var, test yapilmadi")
    quote = api("GET", "/api/XAUUSD")
    if quote.get("stale") is True or quote.get("marketState") != "open":
        raise SystemExit("SONUC piyasa kapali veya fiyat eski, test yapilmadi")
    ask = float(quote["ask"])
    signal = hull.analyze(load_candles(DEFAULT_PATH))
    stop = signal["hma"] - 1.5 * signal["atr"]
    if stop >= ask - 0.5 * signal["atr"]:  # HullMA fiyatin ustundeyse test icin fiyattan olc
        stop = ask - 1.5 * signal["atr"]
    stop, target = round(stop, 2), round(ask + 3 * (ask - stop), 2)
    print(f"SONUC istenen: fiyat={ask} stop={stop} hedef={target}")
    result = api("POST", "/api/demo/orders", {"symbol": "XAUUSD", "side": "buy", "volume": 0.01,
                                             "stopLoss": stop, "takeProfit": target,
                                             "comment": "SL/TP DEMO testi"})
    pos = result.get("position") or {}
    if pos.get("id") is None:
        raise SystemExit(f"SONUC emir acilmadi: {str(result)[:300]}")
    lines = []
    try:
        time.sleep(90)
        seen = next((p for p in positions() if p.get("id") == pos["id"]), None)
        if seen:
            ok = (abs(float(seen.get("stopLoss") or 0) - stop) < 0.05
                  and abs(float(seen.get("takeProfit") or 0) - target) < 0.05)
            lines.append(f"kayitli: giris={seen.get('openPrice')} stop={seen.get('stopLoss')} "
                         f"hedef={seen.get('takeProfit')} eslesme={'EVET' if ok else 'HAYIR'}")
        else:
            lines.append("pozisyon 90 saniye icinde kendiliginden kapanmis")
    finally:
        if any(p.get("id") == pos["id"] for p in positions()):
            closed = api("POST", f"/api/demo/positions/{pos['id']}/close", {})
            profit = sum(float(d.get("profit", 0) or 0) for d in closed.get("deals") or [])
            lines.append(f"kapatildi: kar/zarar={profit:+.2f} USD")
        lines.append(f"acik XAUUSD pozisyonu: {len(positions())}")
        for line in lines:
            print("SONUC", line)
        tracker.send("BiQuote DEMO stop/hedef testi\n" + f"istenen stop={stop} hedef={target}\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
