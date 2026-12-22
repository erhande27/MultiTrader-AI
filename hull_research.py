"""
HullMA+RSI arastirmasi: ana kural (hull.py) ayni kalir, her ek kural TEK TEK denenir.
Yalnizca gecmis veri; botlara ve hesaplara dokunmaz. Sonuc R cinsindendir (1R = stopta kaybedilen).
Giris sinyalden sonraki mumun acilisi; ayni mumda stop ve hedef varsa STOP sayilir.
"""
import os
from datetime import datetime, timezone

import hull
import strategy

COST = 0.001  # yon basina komisyon + kayma (varsayim)
TRAIN = 0.6
STOCKS = ("AKBNK", "ASELS", "BIMAS", "EKGYO", "EREGL", "FROTO", "GARAN", "ISCTR", "KCHOL", "PETKM",
          "SAHOL", "SASA", "SISE", "TCELL", "THYAO", "TOASO", "TUPRS", "YKBNK")

# ad: (filtre(ozellik, yon), hedef R, 1R'de stop girise)
VARIANTS = {
    "0 ANA STRATEJI": (None, 3.0, False),
    "1 yalnizca long": (lambda f, way: way == 1, 3.0, False),
    "2 EMA200 trend yonu": (lambda f, way: way * (f["close"] - f["ema200"]) > 0, 3.0, False),
    "3 HullMA egimi/rengi": (lambda f, way: way * f["slope"] > 0, 3.0, False),
    "4 RSI 50 tarafi": (lambda f, way: way * (f["rsi"] - 50) > 0, 3.0, False),
    "5 hacim > 20 ort.": (lambda f, way: f["volume_ok"], 3.0, False),
    "6 hedef 2R": (None, 2.0, False),
    "7 1R'de basabas": (None, 3.0, True),
}


def signals(rows):
    """[(mum no, yon, stop, ozellikler)]"""
    out = []
    for i in range(220, len(rows) - 1):
        window = rows[max(0, i + 1 - strategy.WINDOW):i + 1]
        s = hull.analyze(window)
        if s["action"] == "HOLD":
            continue
        closes = [c[4] for c in window]
        volumes = [c[5] for c in window[-20:]]
        features = {"close": closes[-1], "ema200": strategy.ema(closes, 200), "rsi": strategy.rsi(closes),
                    "slope": s["hma"] - hull.hma(closes[:-1]),
                    "volume_ok": rows[i][5] > sum(volumes) / len(volumes)}
        out.append((i, 1 if s["action"] == "BUY" else -1, hull.stop_price(s), features))
    return out


def trades(rows, found, keep, reward, breakeven):
    """[(giris zamani, R)] - ayni anda tek pozisyon, cikis yalnizca stop/hedef."""
    out, free = [], 0
    for i, way, stop, features in found:
        if i < free or (keep and not keep(features, way)):
            continue
        entry = rows[i + 1][1]
        risk = way * (entry - stop)
        if risk <= 0:
            continue
        target = entry + way * reward * risk
        for j in range(i + 1, len(rows)):
            _, opening, high, low = rows[j][:4]
            worst, best = (low, high) if way == 1 else (high, low)
            if way * (worst - stop) <= 0:
                price = opening if way * (opening - stop) < 0 else stop  # bosluk
            elif way * (best - target) >= 0:
                price = target
            else:
                if breakeven and way * (best - entry) >= risk:
                    stop = entry
                continue
            out.append((rows[i + 1][0], (way * (price - entry) - COST * (entry + price)) / risk))
            free = j
            break
        else:
            break  # sonu gelmemis islem sayilmaz
    return out


def line(name, train, test):
    def part(values):
        if not values:
            return f"{0:5}{'-':>6}{'-':>8}{'-':>8}"
        wins = 100 * sum(v > 0 for v in values) / len(values)
        return f"{len(values):5}{wins:5.0f}%{sum(values) / len(values):+8.2f}{sum(values):+8.1f}"
    return f"{name:22}{part(train)} |{part(test)}"


def report(title, data):
    data = {s: r for s, r in data.items() if len(r) > 400}
    if not data:
        return f"== {title}: VERI YOK"
    first = min(r[220][0] for r in data.values())
    last = max(r[-1][0] for r in data.values())
    day = lambda t: datetime.fromtimestamp(t, timezone.utc).date()
    lines = [f"== {title} ({len(data)} sembol, {day(first)} .. {day(last)}, son kapanis "
             f"{next(iter(data.values()))[-1][4]:.2f})",
             f"{'kural':22}{'islem':>5}{'kazan':>6}{'ort R':>8}{'top R':>8} |{'islem':>5}{'kazan':>6}{'ort R':>8}{'top R':>8}",
             f"{'':22}{'-- ilk %60':<27} |-- son %40"]
    found = {s: signals(r) for s, r in data.items()}
    sides = {"  (ana: long)": 1, "  (ana: short)": -1}
    rules = list(VARIANTS.items()) + [(n, (lambda f, w, side=side: w == side, 3.0, False)) for n, side in sides.items()]
    for name, (keep, reward, breakeven) in rules:
        train, test = [], []
        for symbol, rows in data.items():
            cut = rows[220 + int((len(rows) - 220) * TRAIN)][0]
            for when, r in trades(rows, found[symbol], keep, reward, breakeven):
                (train if when < cut else test).append(r)
        lines.append(line(name, train, test))
    return "\n".join(lines)


def fetch(symbol, interval="1d"):
    import lab
    import yfinance as yf
    if interval == "4h":
        return lab.resample(lab.fetch(symbol))
    # 2020 ortasindaki BIST endeks olcek degisikligi oncesi alinmaz
    frame = yf.Ticker(symbol).history(start="2018-01-01" if symbol != "XU030.IS" else "2020-08-01",
                                      interval="1d", auto_adjust=True)
    rows = [(int(i.timestamp()), float(r.Open), float(r.High), float(r.Low), float(r.Close), float(r.Volume))
            for i, r in frame.iterrows()]
    return [r for r in rows if min(r[1:5]) > 0 and r[3] <= min(r[1], r[4]) and r[2] >= max(r[1], r[4])]


def main():
    sets = (("XU030 gunluk", {"XU030.IS": fetch("XU030.IS")}),
            ("BIST30 hisseleri gunluk", {s: fetch(s + ".IS") for s in STOCKS}),
            ("Altin 4 saatlik", {"GC=F": fetch("GC=F", "4h")}),
            ("Altin gunluk", {"GC=F": fetch("GC=F")}))
    for title, data in sets:
        text = report(title, data)
        print(text, flush=True)
        path = os.environ.get("GITHUB_STEP_SUMMARY")
        if path:
            with open(path, "a", encoding="utf-8") as file:
                file.write("```\n" + text + "\n```\n")


if __name__ == "__main__":
    main()
