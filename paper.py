"""
Otomatik SANAL al-sat. Gercek emir gondermez.
Her calismada bir tur yapar, hesabi paper_state.json icinde saklar,
alis ve satislari Telegram'a bildirir.
Not: bu strateji gecmis testte zarar etti; amac yalnizca izlemektir.
"""
import logging
import os
import time
from dataclasses import replace

import alerts
import bot
import broker
import guards
import news
import market_data
import tracker
import strategy
from config import CONFIG

CFG = replace(CONFIG, strategy="breakout", timeframe_seconds=14400,
              atr_stop=2.5, reward_ratio=2.0, state_file="paper_state.json")


def make_veto(rejected, cfg, check=news.check):
    """Disiplin, denetci ve haber sirayla bakar."""
    def veto(state, symbol, market, price, atr, now):
        reason = guards.discipline(state, now) or guards.critic(market, price, atr, cfg)
        if not reason:
            status, count, titles = check(symbol, now)
            if status == "OLUMSUZ":
                reason = "olumsuz haber: " + " | ".join(titles)
            elif status == "YOK":
                reason = "haber alinamadi, emin olmadan alim yok"
        if reason:
            rejected.append(f"BEKLE {symbol}: {reason}")
        return reason
    return veto


def step(state, fetch, now=None, cfg=CFG, veto=None):
    """Bir tur calistirir; (ozet, yeni alis/satis satirlari) doner."""
    before = set((s, p["opened"]) for s, p in state["positions"].items())
    count = len(state["trades"])
    result = bot.run_once(state, fetch, now, cfg, veto)
    events = [f"SATIS {t['symbol']} fiyat {t['exit']:.5g} K/Z {t['pnl']:+.2f} $ ({t['reason']})"
              for t in state["trades"][count:]]
    events += [f"ALIS {s} fiyat {p['entry']:.5g} stop {p['stop']:.5g} hedef {p['target']:.5g}"
               for s, p in state["positions"].items() if (s, p["opened"]) not in before]
    return result, events


def summary(result):
    return (f"Sanal bakiye: {result['bakiye']:.2f} $\n"
            f"Acik: {', '.join(result['acik']) or 'yok'}\n"
            f"Kapanan islem: {result['islem_sayisi']}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    received, latest, snapshots = [], {}, {}

    def fetch(market, symbol):
        candles = market_data.fetch(market, symbol, 1000)
        received.append(bool(candles))
        latest[symbol] = candles[-1][0] if candles else None
        snapshots[symbol] = candles
        return candles

    state = broker.load(CFG.state_file, CFG)
    rejected = []
    result, events = step(state, fetch, veto=make_veto(rejected, CFG))
    if not any(received):
        raise SystemExit("Hicbir sembol icin veri alinamadi")
    events += alerts.warnings(state, latest, CFG.symbols, time.time())

    # Her BUY ve SELL kosulunu ayri ayri raporla; strateji kurallarini degistirme.
    diagnostics = []
    for _, symbol in CFG.symbols:
        raw = snapshots.get(symbol, [])
        closed_1h = market_data.closed_candles(raw, time.time(), 3600)
        closed_4h = market_data.resample(closed_1h, CFG.timeframe_seconds)
        closed_4h = [c for c in closed_4h if c[0] + CFG.timeframe_seconds <= time.time()]
        signal = strategy.analyze(closed_4h, CFG.strategy) if closed_4h else {
            "action": "HOLD", "score": 0.0, "atr": 0.0
        }
        line = (f"TANI {symbol}: 1saat_mum={len(closed_1h)}, "
                f"tamamlanmis_4saat_mum={len(closed_4h)}/220, "
                f"sinyal={signal['action']}, puan={signal.get('score', 0.0):.3f}")
        if len(closed_4h) < 220:
            line += "; ENGEL: 220 tamamlanmis 4 saatlik mum yetersiz"
        elif signal["action"] == "HOLD":
            window = closed_4h[-strategy.WINDOW:]
            closes = [c[4] for c in window]
            highs = [c[2] for c in window]
            lows = [c[3] for c in window]
            close = closes[-1]
            ema200 = strategy.ema(closes, 200)
            breakout = max(highs[-49:-1])
            sell_level = min(lows[-25:-1])
            atr_value = strategy.atr(window)
            extension = ((close - breakout) / atr_value
                         if atr_value > 0 else float("inf"))
            blockers = []
            if close <= ema200:
                blockers.append("BUY close<=EMA200")
            if atr_value <= 0:
                blockers.append("BUY ATR sifir/gecersiz")
            if close <= breakout:
                blockers.append("BUY close<=breakout")
            if extension > strategy.MAX_BREAKOUT_EXTENSION_ATR:
                blockers.append("BUY uzama_ATR>0.75")
            if close >= sell_level:
                blockers.append("SELL kapanis son 24 mum dip seviyesinin altinda degil")
            line += (f"; close={close:.5f}, EMA200={ema200:.5f}, "
                     f"breakout={breakout:.5f}, SELL_seviyesi={sell_level:.5f}, "
                     f"ATR={atr_value:.5f}, uzama_ATR={extension:.3f}; "
                     f"ENGELLER: {' | '.join(blockers) or 'strateji kosulu kontrol edilmeli'}")
        diagnostics.append(line)

    # Once kaydet: bildirim hatasi islemi kaybettirmesin.
    broker.save(state, CFG.state_file)
    text = summary(result)
    if diagnostics:
        text += "\n" + "\n".join(diagnostics)
    now = time.time()
    checks = [(s, news.check(s, now)) for _, s in CFG.symbols]
    working = sum(c[0] != "YOK" for _, c in checks)
    negative = [s for s, c in checks if c[0] == "OLUMSUZ"]
    text += (f"\nHaber: {working}/{len(checks)} sembolde okundu, "
             f"{sum(c[1] for _, c in checks)} baslik; olumsuz: {', '.join(negative) or 'yok'}")
    if rejected:
        text += "\n" + "\n".join(rejected)
    if state["halted"]:
        text += "\nDIKKAT: %5 dusus kilidi aktif, yeni alim yok."
    print("\n".join(events + [text]))
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("\n\n".join(events + text.split("\n")) + "\n")
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if events or manual:
        tracker.send("AL-SAT BOTU (SANAL)\n" + "\n".join(events + [text]))


if __name__ == "__main__":
    alerts.run("Al-sat botu", main)
