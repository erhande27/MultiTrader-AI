"""Anlik durum raporu (salt okunur): sembol basina gosterge durumu ve son 90 gunun sinyalleri."""
import time
from datetime import datetime, timedelta, timezone

import hull
import market_data
import paper
import strategy

day = lambda t: datetime.fromtimestamp(t, timezone(timedelta(hours=3))).strftime("%d.%m")
now = time.time()
print("DURUM sembol|son mum|kapanis|HullMA|RSI|RSI ort|sinyal")
history = []
for market, symbol in paper.CFG.symbols:
    rows = [r for r in market_data.fetch_daily(market, symbol) if r[0] + 86400 <= now]
    name = symbol[:-3]
    if len(rows) < 300:
        print(f"DURUM {name}|VERI YOK")
        continue
    closes = [c[4] for c in rows[-400:]]
    values = [strategy.rsi(closes[:i]) for i in range(len(closes) - 13, len(closes) + 1)]
    s = hull.analyze(rows)
    print(f"DURUM {name}|{day(rows[-1][0])}|{closes[-1]:.2f}|{s['hma']:.2f}|{values[-1]:.0f}|{sum(values)/14:.0f}|{s['action']}")
    busy = 0
    for i in range(len(rows) - 90, len(rows)):
        signal = hull.analyze(rows[max(0, i - 399):i + 1])
        if i < busy or signal["action"] != "BUY" or rows[i][0] < now - 90 * 86400:
            continue
        stop = hull.stop_price(signal)
        entry = rows[i + 1][1] if i + 1 < len(rows) else rows[i][4]
        if entry <= stop:
            continue
        target, result, busy = entry + 3 * (entry - stop), None, len(rows)
        for j in range(i + 1, len(rows)):
            _, o, h, l = rows[j][:4]
            price = (min(o, stop) if l <= stop else max(o, target) if h >= target else None)
            if price:
                result, busy = ("STOP" if l <= stop else "HEDEF", price, rows[j][0]), j
                break
        kind, price, when = result or ("ACIK", closes[-1], rows[-1][0])
        history.append((rows[i][0], f"ISLEM {name}|{day(rows[i][0])}|{entry:.2f}|{stop:.2f}|{target:.2f}|"
                        f"{kind}|{day(when)}|{(price / entry - 1) * 100:+.1f}%|{(price - entry) / (entry - stop):+.2f}R"))
for _, text in sorted(history):
    print(text)
