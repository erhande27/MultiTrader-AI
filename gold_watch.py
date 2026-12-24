"""
Altin gunluk breakout IZLEYICISI (yalniz AL). Sanal takip ve bildirim: EMIR GONDERMEZ.
Botlarin hesaplarina ve durum dosyalarina dokunmaz. Sanal hesap her calismada baslangic
tarihinden itibaren fiyat gecmisinden yeniden hesaplanir.

  python gold_watch.py          # yalnizca yazdirir
  python gold_watch.py --send   # olay varsa Telegram'a da gonderir
"""
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone

import gold_lab
import strategy
from config import CONFIG, for_market

START = datetime(2026, 12, 24, tzinfo=timezone.utc).timestamp()


def report(candles, cfg, now, start=START):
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
    state = (f"Altin {last[4]:.2f} | EMA200 {strategy.ema(closes, 200):.2f} | "
             f"48 gun tepe {max(c[2] for c in candles[-49:-1]):.2f} | "
             f"kapanan sanal islem {len(trades)}, net {sum(t['pnl'] for t in trades):+.2f} $")
    if pos:
        state += f" | acik: giris {pos['entry']:.2f} stop {pos['stop']:.2f}"
        if cfg.reward_ratio < 100:
            state += f" hedef {pos['target']:.2f}"
    return state, events


def main(send=False):
    candles = gold_lab.daily_history()
    if len(candles) < 800:
        raise SystemExit("ALTIN VERISI YETERSIZ")
    cfg, now = for_market(CONFIG, "gold"), time.time()
    state, events = report(candles, cfg, now)
    # DENEY: ayni giris, kar hedefi yok (stop veya 24 gunluk dip ile cikis). Ana stratejiyi etkilemez.
    trial, trial_events = report(candles, replace(cfg, reward_ratio=1e9), now)
    events += [f"DENEY: {e}" for e in trial_events]
    state += f"\nDENEY (hedefsiz) | {trial.split(' | ', 3)[3]}"
    message = "\n".join(["ALTIN IZLEYICI (sanal, emir yok)", *events, state])
    print(message)
    if send and events:
        import tracker
        tracker.send(message)


if __name__ == "__main__":
    if "--send" in sys.argv:
        import alerts
        alerts.run("Altin izleyici", lambda: main(True))
    else:
        main()
