"""
Otomatik SANAL al-sat. Gercek emir gondermez.
Her calismada bir tur yapar, hesabi paper_state.json icinde saklar,
alis ve satislari Telegram'a bildirir.
Not: bu paper calistiricisi Yahoo GC=F altin vadeli kontratini kullanir; BiQuote XAUUSD spot verisi degildir. Strateji gecmis testte elenmistir; yalnizca sanal izleme icindir.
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
from config import CONFIG

# Tek dogruluk kaynagi config.py: backtest ve paper bot ayni risk ayarlarini kullanir.
# Bu calistirici yalnizca broker.py sanal defterini kullanir; emir API cagirmasi yapmaz.
CFG = replace(CONFIG, state_file="paper_state.json")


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
    received, latest = [], {}

    def fetch(market, symbol):
        candles = market_data.fetch(market, symbol, 1000)
        received.append(bool(candles))
        latest[symbol] = candles[-1][0] if candles else None
        return candles

    state = broker.load(CFG.state_file, CFG)
    rejected = []
    result, events = step(state, fetch, veto=make_veto(rejected, CFG))
    if not any(received):
        raise SystemExit("Hicbir sembol icin veri alinamadi")
    events += alerts.warnings(state, latest, CFG.symbols, time.time())
    # once kaydet: bildirim hatasi islemi kaybettirmesin
    broker.save(state, CFG.state_file)
    text = summary(result)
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
