"""
ACILIS KIRILIMI (5 dk) + VWAP + goreceli hacim - yalnizca GECMIS VERI TESTI.
Botlara, hesaplara ve diger stratejilere dokunmaz. Kar garantisi yoktur.

Kural (ABD hisse/ETF, normal seans, New York saati):
  aralik : 09:30 mumu; yukselen mumda yalniz AL, dusen mumda yalniz SHORT
  hacim  : ilk mum hacmi >= onceki 14 gunun ilk mum ortalamasinin 1.5 kati
  sinyal : 15:00'ten once kapanan mum araligi VWAP ile ayni yonde kirar
  giris  : sonraki mumun acilisi (+ kayma)
  stop   : araligin diger ucu (ayni mumda degerse stop sayilir)
  cikis  : 15:55 mumunun acilisi; gunde en fazla 1 islem

Kullanim:
  python orb_vwap.py                       # Yahoo (son ~60 gun, kucuk ornek)
  python orb_vwap.py --csv QQQ=qqq.csv     # sutunlar: time(epoch sn),open,high,low,close,volume
"""
import argparse
import csv
import logging
import math
from datetime import datetime
from zoneinfo import ZoneInfo

from config import CONFIG, for_market

NY = ZoneInfo("America/New_York")
SYMBOLS = ("QQQ", "SPY", "NVDA", "TSLA", "AMD")
OPEN_MINUTE = 9 * 60 + 30
LAST_SIGNAL_END = 15 * 60
EXIT_MINUTE = 15 * 60 + 55
RVOL_DAYS = 14
MIN_RVOL = 1.5
MIN_TRADES = 100
MIN_PROFIT_FACTOR = 1.3


def sessions(candles):
    """{tarih: [(dakika, mum), ...]} - yalnizca normal seans mumlari."""
    days = {}
    for row in sorted(candles):
        when = datetime.fromtimestamp(row[0], NY)
        minute = when.hour * 60 + when.minute
        if OPEN_MINUTE <= minute < 16 * 60:
            days.setdefault(when.date(), []).append((minute, row))
    return days


def day_trade(bars, long_only=False):
    """Tek gun. (yon, giris_fiyati, stop, cikis_fiyati, neden) veya None; kayma haric."""
    first = bars[0][1]
    high, low = first[2], first[3]
    side = 1 if first[4] > first[1] else -1 if first[4] < first[1] else 0
    if side == 0 or (long_only and side < 0):
        return None
    money = volume = 0.0
    for i, (minute, row) in enumerate(bars[:-1]):
        money += (row[2] + row[3] + row[4]) / 3 * row[5]
        volume += row[5]
        if i == 0 or minute + 5 > LAST_SIGNAL_END or volume <= 0:
            continue
        vwap, close = money / volume, row[4]
        level = high if side > 0 else low
        if (close - level) * side <= 0 or (close - vwap) * side <= 0:
            continue
        stop = low if side > 0 else high
        entry = bars[i + 1][1][1]
        if (entry - stop) * side <= 0:
            return None  # acilis boslugu stopu gecmis
        for later_minute, later in bars[i + 1:]:
            if later_minute >= EXIT_MINUTE:
                return side, entry, stop, later[1], "GUN_SONU"
            if (side > 0 and later[3] <= stop) or (side < 0 and later[2] >= stop):
                fill = min(later[1], stop) if side > 0 else max(later[1], stop)
                return side, entry, stop, fill, "STOP"
        return side, entry, stop, bars[-1][1][4], "GUN_SONU"  # yarim gun
    return None


def backtest(candles, cfg, long_only=False):
    """Tek sembol, tek hesap. candles: (zaman, acilis, yuksek, dusuk, kapanis, hacim)."""
    cash, opening_volumes, trades = cfg.starting_capital, [], []
    for day, bars in sorted(sessions(candles).items()):
        if bars[0][0] != OPEN_MINUTE:
            continue
        first_volume = bars[0][1][5]
        recent = opening_volumes[-RVOL_DAYS:]
        active = len(recent) == RVOL_DAYS and first_volume >= MIN_RVOL * sum(recent) / RVOL_DAYS > 0
        opening_volumes.append(first_volume)
        result = day_trade(bars, long_only) if active else None
        if not result:
            continue
        side, entry, stop, leave, reason = result
        entry *= 1 + side * cfg.slippage
        leave *= 1 - side * cfg.slippage
        distance = abs(entry - stop)
        qty = min(cash * cfg.risk_per_trade / distance, cash * cfg.max_position_fraction / entry)
        pnl = qty * ((leave - entry) * side - (entry + leave) * cfg.fee_rate)
        cash += pnl
        trades.append({"day": day, "side": side, "pnl": pnl, "r": pnl / (qty * distance), "reason": reason})
    return trades


def summary(trades, start):
    """Kapanan islemlerden ozet; dusus gun ici acik zarari icermez."""
    gains = sum(t["pnl"] for t in trades if t["pnl"] > 0)
    losses = -sum(t["pnl"] for t in trades if t["pnl"] < 0)
    equity = peak = start
    worst = 0.0
    for t in sorted(trades, key=lambda t: t["day"]):
        equity += t["pnl"]
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak)
    n = len(trades)
    return {"islem": n,
            "kazanma_%": round(100 * sum(t["pnl"] > 0 for t in trades) / n, 1) if n else 0.0,
            "ort_R": round(sum(t["r"] for t in trades) / n, 3) if n else 0.0,
            "net": round(equity - start, 2),
            "profit_factor": round(gains / losses, 2) if losses else (math.inf if gains else 0.0),
            "en_buyuk_dusus_%": round(100 * worst, 2)}


def load_csv(path):
    with open(path, newline="") as handle:
        return [tuple(float(row[k]) for k in ("time", "open", "high", "low", "close", "volume"))
                for row in csv.DictReader(handle)]


def fetch(symbol):
    try:
        import yfinance as yf
        data = yf.Ticker(symbol).history(period="60d", interval="5m", auto_adjust=True)
        return [(i.timestamp(), r.Open, r.High, r.Low, r.Close, r.Volume) for i, r in data.iterrows()]
    except Exception as error:
        logging.error("%s verisi alinamadi: %s", symbol, error)
        return []


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", nargs="*", metavar="SEMBOL=DOSYA")
    parser.add_argument("--long-only", action="store_true")
    args = parser.parse_args(argv)
    cfg = for_market(CONFIG, "stock")
    if args.csv:
        data = {name: load_csv(path) for name, path in (item.split("=", 1) for item in args.csv)}
    else:
        data = {symbol: fetch(symbol) for symbol in SYMBOLS}
    everything = []
    for symbol, candles in data.items():
        if not candles:
            print(f"{symbol}: VERI YOK")
            continue
        trades = backtest(candles, cfg, args.long_only)
        everything += trades
        print(symbol, summary(trades, cfg.starting_capital))
    total = summary(everything, cfg.starting_capital)
    print("TOPLAM (her sembol ayri hesap)", total)
    if total["islem"] < MIN_TRADES:
        print(f"SONUC: YETERSIZ ORNEK ({total['islem']} < {MIN_TRADES}); karar verilemez.")
    elif total["profit_factor"] < MIN_PROFIT_FACTOR:
        print("SONUC: BASARISIZ; botlara eklenmemeli.")
    else:
        print("SONUC: On eleme gecildi; farkli donemde ve demo hesapta dogrulanmali.")


if __name__ == "__main__":
    main()
