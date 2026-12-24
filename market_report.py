"""Altin ve kripto durum raporu + mevcut stratejilerin gecmis testi. Yalnizca okur, emir vermez."""
import time
from dataclasses import replace
from datetime import datetime, timezone

import backtester
import market_data
import strategy
from config import CONFIG, for_market

MARKETS = (("ALTIN (GC=F vadeli)", "GC=F", "gold"),
           ("BTC", "BTC-USD", "yahoo"),
           ("ETH", "ETH-USD", "yahoo"))


def day(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).date()


def main():
    now = time.time()
    for name, symbol, market in MARKETS:
        daily = market_data.closed_candles(market_data.fetch_daily(market, symbol), now, 86400)
        if len(daily) < 220:
            raise SystemExit(f"{name}: VERI YOK/YETERSIZ")
        closes = [c[4] for c in daily]
        last = closes[-1]
        print(f"=== {name} | son kapanis {last:.2f} ({day(daily[-1][0])})")
        bars = (7, 30, 90) if market == "yahoo" else (5, 21, 63)
        for label, back in zip(("1 hafta", "1 ay", "3 ay"), bars):
            print(f"DEGISIM {label}: {100 * (last / closes[-1 - back] - 1):+.1f}%")
        for period in (20, 50, 200):
            print(f"EMA{period}: {strategy.ema(closes[-400:], period):.2f}")
        print(f"RSI14: {strategy.rsi(closes[-400:]):.1f}")
        print(f"ATR14: {100 * strategy.atr(daily[-400:]) / last:.2f}%")
        print(f"20 MUM tepe/dip: {max(c[2] for c in daily[-20:]):.2f} / {min(c[3] for c in daily[-20:]):.2f}")
        hourly = market_data.fetch(market, symbol, limit=20000)
        candles = market_data.resample(hourly, 14400)
        if len(candles) < 500:
            raise SystemExit(f"{name}: 4 SAATLIK VERI YETERSIZ")
        print(f"TEST donemi: {day(candles[0][0])} - {day(candles[-1][0])}")
        cfg = for_market(CONFIG, market)
        for kind in strategy.NAMES:
            for label, start in (("tum", 0), ("son%40", int(len(candles) * 0.6))):
                r = backtester.run(symbol, candles, replace(cfg, strategy=kind), start=start,
                                   market=market, full_team=True)
                print(f"TEST {kind} {label}: net {r['son_bakiye'] - cfg.starting_capital:+.2f} islem {r['islem']} "
                      f"kazanma {r['kazanma_%']} dusus {r['en_buyuk_dusus_%']} kilit {r['kilitlendi']}")


if __name__ == "__main__":
    main()
