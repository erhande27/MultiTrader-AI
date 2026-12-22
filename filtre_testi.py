"""XU030 trend filtresi testi (salt okunur) + gunluk veri boslugu teshisi."""
import logging
import time
from dataclasses import replace

import broker
import hull
import hull_research
import market_data
import paper
import simulate
import strategy

logging.disable(logging.WARNING)
now = time.time()

import yfinance as yf
for s in ("XU030.IS", "ISCTR.IS"):
    print("TESHIS", s, "ham gunluk:")
    frame = yf.Ticker(s).history(period="10d", interval="1d", auto_adjust=True)
    for i, r in frame.tail(3).iterrows():
        print("TESHIS  ", i, r.Open, r.High, r.Low, r.Close)
    d = market_data.fetch_daily("bist", s)
    h = market_data.fetch("bist", s, 500)
    full = market_data.complete_daily(d, h, now)
    print("TESHIS  temiz son:", time.strftime("%d.%m", time.gmtime(d[-1][0] + 10800)), d[-1][4],
          "| tamamlanmis son:", time.strftime("%d.%m", time.gmtime(full[-1][0] + 10800)), full[-1][4])

data = {}
for market, s in paper.CFG.symbols:
    rows = [r for r in market_data.fetch_daily(market, s) if r[0] + 86400 <= now]
    if len(rows) > 400:
        data[s] = rows
index = data["XU030.IS"]
closes = [r[4] for r in index]
times = [r[0] for r in index]
flags = {"filtre yok": [True] * len(index), "XU030 > HullMA": [], "XU030 HullMA yukselen": [],
         "XU030 > EMA50": [], "XU030 > EMA200": []}
for i in range(len(index)):
    if i < 200:
        for name in list(flags)[1:]:
            flags[name].append(False)
        continue
    part = closes[max(0, i - 399):i + 1]
    flags["XU030 > HullMA"].append(part[-1] > hull.hma(part))
    flags["XU030 HullMA yukselen"].append(hull.hma(part) > hull.hma(part[:-1]))
    flags["XU030 > EMA50"].append(part[-1] > strategy.ema(part, 50))
    flags["XU030 > EMA200"].append(part[-1] > strategy.ema(part, 200))


def allowed(name, moment):
    """moment aninda bilinen (kapanmis) son XU030 mumu."""
    i = len([t for t in times if t + 86400 <= moment]) - 1
    return i >= 0 and flags[name][i]


memo, analyze = {}, hull.analyze


def cached(candles):
    key = (candles[0], candles[-1], len(candles))
    if key not in memo:
        memo[key] = analyze(candles)
    return memo[key]


hull.analyze = cached

# 1) Sinyal bazinda (portfoy siniri yok): ilk %60 / son %40 / son 90 gun
found = {s: hull_research.signals([r + (0,) for r in rows]) for s, rows in data.items()}
split = index[220 + int((len(index) - 220) * 0.6)][0]
print("SINYAL filtre|ilk60 n,kazan,ortR|son40 n,kazan,ortR|son90gun n,kazan,ortR")
for name in flags:
    parts = [[], [], []]
    for s, rows in data.items():
        keep = lambda f, way, name=name: way == 1 and allowed(name, f["time"] + 86400)
        marked = [(i, way, stop, dict(f, time=rows[i][0])) for i, way, stop, f in found[s]]
        for when, r in hull_research.trades(rows, marked, keep, 3.0, False):
            parts[0 if when < split else 1].append(r)
            if when >= now - 90 * 86400:
                parts[2].append(r)
    text = "|".join(f"{len(v)},{100 * sum(x > 0 for x in v) / len(v):.0f}%,{sum(v) / len(v):+.2f}" if v else "0" for v in parts)
    print(f"SINYAL {name}|{text}")

# 2) Botun kendi kodu (en fazla 3 pozisyon; kilitli ve kilitsiz)
real_open = broker.open_at_stop
first = times[220]
print("BOT filtre|kilit|donem|getiri|dusus|islem|kazanan|kilit gunu")
for name in flags:
    def gated(state, symbol, side, price, stop, when, cfg, name=name):
        return real_open(state, symbol, side, price, stop, when, cfg) if allowed(name, when) else None
    broker.open_at_stop = gated
    for lock, cfg in (("kilitli", paper.CFG), ("kilitsiz", replace(paper.CFG, max_total_drawdown=1.0))):
        for label, start in (("tum", first), ("son40", split)):
            r = simulate.run_daily(data, start, cfg)
            day = f"{(r['kilit'] - start) / 86400:.0f}" if r["kilit"] else "-"
            print(f"BOT {name}|{lock}|{label}|{r['getiri']:+.2f}%|{r['dusus']:.1f}%|{r['islem']}|{r['kazanan']}|{day}", flush=True)
