"""
Altin breakout varyasyonlari - yalnizca GECMIS VERI DENEMESI. Ana stratejiyi (gold_lab) degistirmez.
Secim olcutu (sonuc gorulmeden): altinda uc donemin HEPSINDE tabandan kotu olmayacak net, toplamda daha
yuksek PF; sonra gumus/platin/bakirda (secimde kullanilmayan veri) da tabani gecmeli.
"""
import time

import gold_lab
import market_data
import strategy
from config import CONFIG, for_market

BASE = {"entry": 48, "exit": 24, "stop": 2.5, "target": 2.0, "ext": 0.75, "trail": 0, "slope": 0, "pull": False}
VARIANTS = {
    "taban": {},
    "hedefsiz": {"target": 0},
    "iz_suren_3atr": {"target": 0, "trail": 3.0},
    "uzama_siniri_yok": {"ext": 99},
    "hedef_3R": {"target": 3.0},
    "genis_stop_3.5": {"stop": 3.5},
    "ema200_yukselen": {"slope": 20},
    "kisa_kanal_24": {"entry": 24},
    "uzun_kanal_96": {"entry": 96},
    "geri_cekilme_ekli": {"pull": True},
    "hedefsiz+yukselen": {"target": 0, "slope": 20},
}


def features(candles):
    """Her mum icin, yalnizca o mum ve oncesiyle bilinen degerler."""
    out = [None] * len(candles)
    for i in range(219, len(candles)):
        window = candles[max(0, i + 1 - strategy.WINDOW):i + 1]
        closes = [c[4] for c in window]
        out[i] = {"atr": strategy.atr(window), "ema": strategy.ema(closes, 200),
                  "ema_old": strategy.ema(closes[:-20], 200) if len(closes) >= 220 else None,
                  "rsi": strategy.rsi(closes[-100:])}
    return out


def backtest(candles, facts, cfg, **change):
    p = dict(BASE, **change)
    cash, pos, trades = cfg.starting_capital, None, []

    def close(price, i):
        nonlocal cash, pos
        price *= 1 - cfg.slippage
        pnl = pos["qty"] * (price - pos["entry"] - (price + pos["entry"]) * cfg.fee_rate)
        cash += pnl
        trades.append({"time": candles[i][0], "side": 1, "pnl": pnl})
        pos = None

    for i in range(220, len(candles)):
        _, o, h, l, c = candles[i][:5]
        j = i - 1
        f, last = facts[j], candles[j][4]
        if f is None:
            continue
        exit_now = last < min(x[3] for x in candles[j - p["exit"]:j])
        if pos and exit_now:
            close(o, i)
        elif not pos:
            top = max(x[2] for x in candles[j - p["entry"]:j])
            up = last > f["ema"] and f["atr"] > 0
            if p["slope"]:
                up = up and f["ema_old"] is not None and f["ema"] > f["ema_old"]
            enter = up and 0 < last - top <= p["ext"] * f["atr"]
            if p["pull"] and up and facts[j - 1]:
                enter = enter or facts[j - 1]["rsi"] < 40 <= f["rsi"]
            if enter:
                entry = o * (1 + cfg.slippage)
                distance = p["stop"] * f["atr"]
                qty = min(cash * cfg.risk_per_trade / distance, cash * cfg.max_position_fraction / entry)
                pos = {"entry": entry, "stop": entry - distance, "qty": qty, "peak": entry,
                       "target": entry + p["target"] * distance if p["target"] else float("inf")}
        if pos:
            if l <= pos["stop"]:
                close(min(o, pos["stop"]), i)
            elif h >= pos["target"]:
                close(pos["target"], i)
            elif p["trail"] and facts[i]:  # kapanistan sonra guncellenir, sonraki mumda gecerli
                pos["peak"] = max(pos["peak"], c)
                pos["stop"] = max(pos["stop"], pos["peak"] - p["trail"] * facts[i]["atr"])
    if pos:
        close(candles[-1][4], len(candles) - 1)
    return trades


def history(symbol):
    import yfinance as yf
    data = yf.Ticker(symbol).history(period="max", interval="1d", auto_adjust=True)
    rows = market_data.clean([(i.timestamp(), r.Open, r.High, r.Low, r.Close) for i, r in data.iterrows()])
    return market_data.closed_candles(rows, time.time(), 86400)


def main():
    cfg = for_market(CONFIG, "gold")
    for label, symbol in (("ALTIN", "GC=F"), ("GUMUS", "SI=F"), ("PLATIN", "PL=F"), ("BAKIR", "HG=F")):
        candles = history(symbol)
        if len(candles) < 800:
            raise SystemExit(f"{label}: VERI YETERSIZ")
        facts = features(candles)
        third = len(candles) // 3
        edges = (0, candles[third][0], candles[2 * third][0], 9e12)
        if label == "ALTIN":
            print("KONTROL taban = gold_lab:", gold_lab.summary(gold_lab.backtest(candles, cfg, (1,)), 1000))
        for name, change in VARIANTS.items():
            trades = backtest(candles, facts, cfg, **change)
            parts = " ".join(f"{sum(t['pnl'] for t in trades if edges[n] <= t['time'] < edges[n + 1]):+.0f}"
                             for n in range(3))
            print(f"SONUC {label} {name} | {gold_lab.summary(trades, cfg.starting_capital)} | donemler {parts}")


if __name__ == "__main__":
    main()
