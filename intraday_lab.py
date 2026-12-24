"""
5 dakikalik gun ici stratejiler - yalnizca GECMIS VERI TESTI, botlardan bagimsiz.
Kurallar sonuc gorulmeden sabitlendi; sonuca gore ayar yapilmaz.

  vwap_ema : fiyat EMA9'u VWAP yonunde yeniden keser (EMA9 da VWAP'in ayni tarafinda)
  sweep_fvg: son 6 mumda onceki gunun dibi/tepesi supurulup geri donulur, ardindan ayni yonde bosluk (FVG)
  dun_kirilim: onceki gunun tepesi/dibi, 10 gunluk trend yonunde kirilir

Ortak: sinyal 10:00-15:00, giris sonraki acilis, hedef 2R, 15:55 cikis, gunde en fazla 1 islem,
ayni mumda stop ve hedef degerse STOP. Stop: supurme ucu (sweep_fvg), digerlerinde sinyal mumunun ucu.
"""
from config import CONFIG, for_market
import orb_vwap

REWARD = 2.0
MIN_STOP = 0.001  # fiyatin %0.1'inden dar stop: masraf yutar, atla


def vwap_ema(bars, i, ctx):
    """bars[:i+1] disina bakmaz. (yon, stop) veya None."""
    closes = [b[1][4] for b in bars[:i + 1]]
    if len(closes) < 10:
        return None
    ema = prev = sum(closes[:9]) / 9
    for value in closes[9:]:
        prev, ema = ema, ema + (value - ema) * 0.2
    money = sum((r[2] + r[3] + r[4]) / 3 * r[5] for _, r in bars[:i + 1])
    volume = sum(r[5] for _, r in bars[:i + 1])
    if volume <= 0:
        return None
    vwap, row = money / volume, bars[i][1]
    for side in (1, -1):
        if ((closes[-1] - ema) * side > 0 >= (closes[-2] - prev) * side
                and (ema - vwap) * side > 0):
            return side, row[3] if side > 0 else row[2]
    return None


def sweep_fvg(bars, i, ctx):
    if i < 2:
        return None
    row, older = bars[i][1], bars[i - 2][1]
    recent = [r for _, r in bars[max(0, i - 5):i + 1]]
    for side in (1, -1):
        level = ctx["low"] if side > 0 else ctx["high"]
        ends = [r[3] if side > 0 else r[2] for r in recent]
        swept = any((level - end) * side > 0 and (r[4] - level) * side > 0 for r, end in zip(recent, ends))
        gap = row[3] > older[2] if side > 0 else row[2] < older[3]
        if swept and gap:
            return side, min(ends) if side > 0 else max(ends)
    return None


def dun_kirilim(bars, i, ctx):
    if i < 1 or ctx["trend"] == 0:
        return None
    side, row = ctx["trend"], bars[i][1]
    level = ctx["high"] if side > 0 else ctx["low"]
    if (row[4] - level) * side > 0 >= (bars[i - 1][1][4] - level) * side:
        return side, row[3] if side > 0 else row[2]
    return None


STRATEGIES = {"vwap_ema": vwap_ema, "sweep_fvg": sweep_fvg, "dun_kirilim": dun_kirilim}


def day_trade(bars, signal, ctx):
    for i in range(len(bars) - 1):
        end = bars[i][0] + 5
        if not 10 * 60 <= end <= orb_vwap.LAST_SIGNAL_END:
            continue
        found = signal(bars, i, ctx)
        if not found:
            continue
        side, stop = found
        entry = bars[i + 1][1][1]
        if (entry - stop) * side < entry * MIN_STOP:
            continue
        target = entry + side * REWARD * abs(entry - stop)
        for minute, row in bars[i + 1:]:
            if minute >= orb_vwap.EXIT_MINUTE:
                return side, entry, stop, row[1], "GUN_SONU"
            if (row[3] <= stop) if side > 0 else (row[2] >= stop):
                return side, entry, stop, min(row[1], stop) if side > 0 else max(row[1], stop), "STOP"
            if (row[2] >= target) if side > 0 else (row[3] <= target):
                return side, entry, stop, target, "HEDEF"
        return side, entry, stop, bars[-1][1][4], "GUN_SONU"
    return None


def backtest(candles, cfg, signal):
    cash, history, trades = cfg.starting_capital, [], []
    for day, bars in sorted(orb_vwap.sessions(candles).items()):
        if len(history) >= 10:
            closes = [h[2] for h in history[-10:]]
            average = sum(closes) / 10
            ctx = {"high": history[-1][0], "low": history[-1][1],
                   "trend": 1 if closes[-1] > average else -1 if closes[-1] < average else 0}
            result = day_trade(bars, signal, ctx)
            if result:
                side, entry, stop, leave, reason = result
                entry *= 1 + side * cfg.slippage
                leave *= 1 - side * cfg.slippage
                distance = abs(entry - stop)
                qty = min(cash * cfg.risk_per_trade / distance, cash * cfg.max_position_fraction / entry)
                pnl = qty * ((leave - entry) * side - (entry + leave) * cfg.fee_rate)
                cash += pnl
                trades.append({"day": day, "side": side, "pnl": pnl, "r": pnl / (qty * distance), "reason": reason})
        history.append((max(r[2] for _, r in bars), min(r[3] for _, r in bars), bars[-1][1][4]))
    return trades


def main():
    cfg = for_market(CONFIG, "stock")
    data = {s: [tuple(float(x) for x in row) for row in orb_vwap.fetch(s)] for s in orb_vwap.SYMBOLS}
    if not all(data.values()):
        raise SystemExit("VERI EKSIK: test gecersiz.")
    days = sorted({d for c in data.values() for d in orb_vwap.sessions(c)})
    middle = days[10 + (len(days) - 10) // 2]
    for name, signal in STRATEGIES.items():
        trades = []
        print(f"=== {name}")
        for symbol, candles in data.items():
            own = backtest(candles, cfg, signal)
            trades += own
            print(symbol, orb_vwap.summary(own, cfg.starting_capital))
        total = orb_vwap.summary(trades, cfg.starting_capital)
        halves = [orb_vwap.summary([t for t in trades if (t["day"] < middle) == first], cfg.starting_capital)
                  for first in (True, False)]
        print("TOPLAM", total)
        print("ILK YARI", halves[0])
        print("IKINCI YARI", halves[1])
        if total["islem"] < orb_vwap.MIN_TRADES:
            print("SONUC: YETERSIZ ORNEK")
        elif total["profit_factor"] < orb_vwap.MIN_PROFIT_FACTOR or min(h["net"] for h in halves) <= 0:
            print("SONUC: ELENDI")
        else:
            print("SONUC: ADAY (uzun veride ve demo hesapta dogrulanmali)")


if __name__ == "__main__":
    main()
