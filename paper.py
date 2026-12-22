"""
Otomatik SANAL al-sat. Gercek emir gondermez.
Her calismada bir tur yapar, hesabi paper_state.json icinde saklar,
alis ve satislari Telegram'a bildirir.
Strateji: HullMA(23) + RSI(14) kesisimi, long ve short (kurallar: hull.py).
"""
import logging
import os
import time
from dataclasses import replace

import alerts
import bot
import broker
import guards
import hull
import news
import market_data
import tracker
from config import CONFIG

# XU030 + BIST30 hisseleri, gunluk, yalnizca long. Hesap birimi TL (sanal).
STOCKS = ("AKBNK", "ASELS", "BIMAS", "EKGYO", "EREGL", "FROTO", "GARAN", "ISCTR", "KCHOL", "PETKM",
          "SAHOL", "SASA", "SISE", "TCELL", "THYAO", "TOASO", "TUPRS", "YKBNK")
SYMBOLS = tuple(("bist", f"{name}.IS") for name in ("XU030",) + STOCKS)
CFG = replace(CONFIG, strategy="hull", timeframe_seconds=86400, long_only=True, symbols=SYMBOLS,
              index_symbol="XU030.IS", index_ema=50,
              atr_stop=hull.ATR_MULT, reward_ratio=hull.REWARD, state_file="paper_state.json")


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


def step(state, fetch, now=None, cfg=CFG, veto=None, daily=None):
    """Bir tur calistirir; (ozet, yeni alis/satis satirlari) doner."""
    before = set((s, p["opened"]) for s, p in state["positions"].items())
    count = len(state["trades"])
    result = bot.run_once(state, fetch, now, cfg, veto, daily)
    events = [f"{'SHORT KAPAT' if t.get('side') == 'short' else 'SATIS'} {t['symbol']} fiyat {t['exit']:.5g} K/Z {t['pnl']:+.2f} TL ({t['reason']})"
              for t in state["trades"][count:]]
    events += [f"{'SHORT AC' if broker.is_short(p) else 'ALIS'} {s} fiyat {p['entry']:.5g} stop {p['stop']:.5g} hedef {p['target']:.5g}"
               for s, p in state["positions"].items() if (s, p["opened"]) not in before]
    return result, events


def summary(result):
    return (f"Sanal bakiye: {result['bakiye']:.2f} TL\n"
            f"Acik: {', '.join(result['acik']) or 'yok'}\n"
            f"Kapanan islem: {result['islem_sayisi']}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    received, latest = [], {}

    def fetch(market, symbol):
        candles = market_data.fetch(market, symbol, 500)
        received.append(bool(candles))
        latest[symbol] = candles[-1][0] if candles else None
        return candles

    state = broker.load(CFG.state_file, CFG)
    result, events = step(state, fetch, daily=market_data.fetch_daily)
    if not any(received):
        raise SystemExit("Hicbir sembol icin veri alinamadi")
    events += alerts.warnings(state, latest, CFG.symbols, time.time())
    # once kaydet: bildirim hatasi islemi kaybettirmesin
    broker.save(state, CFG.state_file)
    text = summary(result)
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
