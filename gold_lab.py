"""
ALTIN breakout, iki yonlu - yalnizca GECMIS VERI TESTI. Botlara dokunmaz, emir vermez.
Kurallar projedeki "breakout" ile ayni; SHORT aynasidir. Sonuca gore ayar yapilmaz.

  AL   : kapanis EMA200 ustunde ve onceki 48 mumun tepesini en fazla 0.75 ATR asar
  SHORT: tersi
  giris sonraki acilis; stop 2.5 ATR; hedef 2R; 24 mumluk ters uc kirilirsa sonraki acilista cik
Aktarma (swap), vade gecisi ve gecis bosluklari hesaba katilmadi.
"""
import time

import market_data
import strategy
from config import CONFIG, for_market


def signal(window):
    """window: kapanmis mumlar. (giris yonu, atr, cikilacak yon kumesi)"""
    closes = [c[4] for c in window]
    close, atr, trend = closes[-1], strategy.atr(window), strategy.ema(closes, 200)
    top, bottom = (max(c[2] for c in window[-49:-1]), min(c[3] for c in window[-49:-1]))
    side = 0
    if atr > 0 and close > trend and 0 < close - top <= 0.75 * atr:
        side = 1
    elif atr > 0 and close < trend and 0 < bottom - close <= 0.75 * atr:
        side = -1
    exits = set()
    if close < min(c[3] for c in window[-25:-1]):
        exits.add(1)
    if close > max(c[2] for c in window[-25:-1]):
        exits.add(-1)
    return side, atr, exits


def backtest(candles, cfg, sides=(1, -1), allow=None, keep_open=False):
    cash, pos, trades = cfg.starting_capital, None, []

    def close(price, i):
        nonlocal cash, pos
        side = pos["side"]
        price *= 1 - side * cfg.slippage
        pnl = pos["qty"] * ((price - pos["entry"]) * side - (price + pos["entry"]) * cfg.fee_rate)
        cash += pnl
        trades.append({"time": candles[i][0], "side": side, "pnl": pnl})
        pos = None

    for i in range(220, len(candles)):
        _, o, h, l, c = candles[i][:5]
        side, atr, exits = signal(candles[max(0, i - strategy.WINDOW):i])
        if pos and pos["side"] in exits:
            close(o, i)
        elif not pos and side in sides and (allow is None or allow(candles[i][0], side)):
            entry = o * (1 + side * cfg.slippage)
            stop = entry - side * cfg.atr_stop * atr
            qty = min(cash * cfg.risk_per_trade / abs(entry - stop), cash * cfg.max_position_fraction / entry)
            pos = {"side": side, "entry": entry, "stop": stop, "qty": qty,
                   "target": entry + side * cfg.reward_ratio * abs(entry - stop)}
        if pos:  # ayni mumda once stop
            s = pos["side"]
            if (l <= pos["stop"]) if s > 0 else (h >= pos["stop"]):
                close(min(o, pos["stop"]) if s > 0 else max(o, pos["stop"]), i)
            elif (h >= pos["target"]) if s > 0 else (l <= pos["target"]):
                close(pos["target"], i)
    if keep_open:
        return trades, pos
    if pos:
        close(candles[-1][4], len(candles) - 1)
    return trades


def summary(trades, start):
    gain = sum(t["pnl"] for t in trades if t["pnl"] > 0)
    loss = -sum(t["pnl"] for t in trades if t["pnl"] < 0)
    equity = peak = start
    worst = 0.0
    for t in trades:
        equity += t["pnl"]
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak)
    return (f"islem {len(trades)} net {equity - start:+.2f} PF {gain / loss if loss else 0:.2f} "
            f"dusus {100 * worst:.2f}%")


def daily_history():
    import yfinance as yf
    data = yf.Ticker("GC=F").history(period="max", interval="1d", auto_adjust=True)
    rows = market_data.clean([(i.timestamp(), r.Open, r.High, r.Low, r.Close) for i, r in data.iterrows()])
    return market_data.closed_candles(rows, time.time(), 86400)


def main():
    cfg = for_market(CONFIG, "gold")
    hourly = market_data.fetch("gold", "GC=F", limit=20000)
    for label, candles in (("4 SAAT", market_data.resample(hourly, 14400)), ("GUNLUK", daily_history())):
        if len(candles) < 800:
            raise SystemExit(f"{label}: VERI YETERSIZ")
        first, last = time.gmtime(candles[0][0]).tm_year, time.gmtime(candles[-1][0]).tm_year
        print(f"=== {label} {len(candles)} mum, {first}-{last}")
        third = len(candles) // 3
        edges = [candles[third][0], candles[2 * third][0]]
        for name, sides in (("yalniz AL", (1,)), ("yalniz SHORT", (-1,)), ("iki yon", (1, -1))):
            trades = backtest(candles, cfg, sides)
            print(f"{label} | {name} | {summary(trades, cfg.starting_capital)}")
            for part, (lo, hi) in enumerate(((0, edges[0]), (edges[0], edges[1]), (edges[1], 9e12)), 1):
                own = [t for t in trades if lo <= t["time"] < hi]
                years = f"{time.gmtime(max(lo, candles[0][0])).tm_year}-{time.gmtime(min(hi, candles[-1][0])).tm_year}"
                print(f"{label} | {name} | donem{part} {years} | {summary(own, cfg.starting_capital)}")


if __name__ == "__main__":
    main()
