"""
Altin, gumus, platin, bakir gunluk breakout IZLEYICISI (yalniz AL). Sanal takip ve bildirim: EMIR GONDERMEZ.
Botlarin hesaplarina ve durum dosyalarina dokunmaz. Sanal hesap her calismada baslangic
tarihinden itibaren fiyat gecmisinden yeniden hesaplanir.

  python gold_watch.py          # yalnizca yazdirir
  python gold_watch.py --send   # durumu Telegram'a da gonderir
"""
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone

import gold_lab
import market_data
import strategy
from config import CONFIG, for_market

START = datetime(2026, 12, 24, tzinfo=timezone.utc).timestamp()
METALS = (("Altin", "GC=F"), ("Gumus", "SI=F"), ("Platin", "PL=F"), ("Bakir", "HG=F"))


def report(candles, cfg, now, start=START, name="Altin"):
    """(durum metni, olay listesi). Olaylar yalnizca yeni kapanan mum icin uretilir."""
    first = next((i for i, c in enumerate(candles) if c[0] >= start), len(candles))
    trades, pos = gold_lab.backtest(candles[max(0, first - 220):], cfg, (1,), keep_open=True)
    side, _, exits = gold_lab.signal(candles[-strategy.WINDOW:])
    last = candles[-1]
    closes = [c[4] for c in candles[-strategy.WINDOW:]]
    events = []
    if now - (last[0] + 86400) < 86400:  # eski mum icin tekrar bildirim yok
        events += [f"Sanal pozisyon kapandi: {t['pnl']:+.2f} $" for t in trades if t["time"] == last[0]]
        if pos and 1 in exits:
            events.append("Cikis sinyali: sanal pozisyon sonraki acilista kapanacak")
        if not pos and side == 1:
            events.append("AL sinyali: sanal giris sonraki acilista")
    state = (f"{name} {last[4]:.2f} | EMA200 {strategy.ema(closes, 200):.2f} | "
             f"48 gun tepe {max(c[2] for c in candles[-49:-1]):.2f} | "
             f"kapanan sanal islem {len(trades)}, net {sum(t['pnl'] for t in trades):+.2f} $")
    if pos:
        state += f" | acik: giris {pos['entry']:.2f} stop {pos['stop']:.2f}"
        if cfg.reward_ratio < 100:
            state += f" hedef {pos['target']:.2f}"
    return state, events


def plan(candles, cfg, balance=1000.0):
    """AL sinyali icin elle uygulanacak plan. Mesafeler verilir: araci kurum fiyati vadeliden farklidir."""
    price = candles[-1][4]
    distance = cfg.atr_stop * strategy.atr(candles[-strategy.WINDOW:])
    qty = min(balance * cfg.risk_per_trade / distance, balance * cfg.max_position_fraction / price)
    return (f"  stop: giris fiyatinin {distance:.3f} $ (%{100 * distance / price:.1f}) altina, emirle birlikte koy\n"
            f"  ana hedef: girisin {cfg.reward_ratio * distance:.3f} $ ustu (deneyde hedef yok)\n"
            f"  erken cikis: gunluk kapanis son 24 gunun dibinin altina inerse\n"
            f"  miktar: her {balance:.0f} $ bakiye icin en fazla {qty:.4f} birim (ons; bakirda libre), "
            f"yaklasik {qty * price:.0f} $")


def plain(name, candles, main_state, trial_state):
    """Islemden anlamayan biri icin kisa durum."""
    closes = [c[4] for c in candles[-strategy.WINDOW:]]
    price = closes[-1]
    average = strategy.ema(closes, 200)
    level = max(average, max(c[2] for c in candles[-49:-1]))
    trend = "yukari" if price > average else "asagi"
    day = datetime.fromtimestamp(candles[-1][0], timezone.utc).strftime("%d.%m")
    lines = [f"{name}: {price:.2f} $ ({day}) - genel yon {trend}",
             f"  izlenen seviye {level:.2f} $ (%{100 * (level / price - 1):.0f} yukarida)" if level > price
             else f"  izlenen seviye {level:.2f} $ asildi"]
    for label, state in (("ana", main_state), ("deney", trial_state)):
        result = state.split(" | ", 3)[3]
        if "islem 0," not in result or "acik:" in result:
            lines.append(f"  {label} (sanal): {result}")
    return "\n".join(lines)


def history(symbol):
    if symbol == "GC=F":
        return gold_lab.daily_history()
    import yfinance as yf
    data = yf.Ticker(symbol).history(period="max", interval="1d", auto_adjust=True)
    rows = market_data.clean([(i.timestamp(), r.Open, r.High, r.Low, r.Close) for i, r in data.iterrows()])
    return market_data.closed_candles(rows, time.time(), 86400)


def main(send=False):
    cfg, now = for_market(CONFIG, "gold"), time.time()  # diger metallerde de ayni varsayimsal masraf
    events, blocks, missing = [], [], []
    for name, symbol in METALS:
        candles = history(symbol)
        if len(candles) < 800:
            missing.append(name)
            blocks.append(f"{name}: VERI YETERSIZ")
            continue
        if now - (candles[-1][0] + 86400) > 5 * 86400:
            missing.append(name)
            blocks.append(f"{name}: VERI ESKI, sinyale guvenme")
            continue
        state, own = report(candles, cfg, now, name=name)
        # DENEY: ayni giris, kar hedefi yok (stop veya 24 gunluk dip ile cikis). Ana stratejiyi etkilemez.
        trial, trial_own = report(candles, replace(cfg, reward_ratio=1e9), now, name=name)
        events += [f"{name}: {e}" for e in own] + [f"{name} DENEY: {e}" for e in trial_own]
        if any(e.startswith("AL") for e in own + trial_own):
            events.append(plan(candles, cfg))
        blocks.append(plain(name, candles, state, trial))
    message = "\n".join(["ALTIN IZLEYICI (sanal, emir yok)",
                         *(["BUGUN DIKKAT:", *events] if events else ["BUGUN YAPMANIZ GEREKEN: HICBIR SEY."]),
                         "", *blocks])
    print(message)
    if send:  # olay olmasa da gunluk durum: calistigi gorulsun
        import tracker
        tracker.send(message)
    if missing:
        raise SystemExit("VERI YETERSIZ: " + ", ".join(missing))


if __name__ == "__main__":
    if "--send" in sys.argv:
        import alerts
        alerts.run("Altin izleyici", lambda: main(True))
    else:
        main()
