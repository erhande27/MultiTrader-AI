"""
KENDI BOTUN: listeden strateji sec, ayri bir 1000 $ SANAL hesapla calissin.
Her strateji kendi dosyasina yazar: ozel_<strateji>.json. Gercek emir gondermez.
"""
import glob
import logging
import os
import time
from dataclasses import replace
from types import SimpleNamespace

import alerts
import bot
import broker
import guards
import lab
import panel
import strategy
import tracker
from config import CONFIG

CFG = replace(CONFIG, timeframe_seconds=lab.SECONDS)
MAX_BOTS = 3


def path_of(name):
    return f"ozel_{name}.json"


def selected(choice, existing):
    """Calistirilacak stratejiler. Yeni secim en fazla MAX_BOTS hesaba izin verir."""
    names = [n for n in existing if n in lab.STRATEGIES]
    if choice:
        if choice not in lab.STRATEGIES:
            raise SystemExit(f"Bilinmeyen strateji: {choice}")
        if choice not in names:
            if len(names) >= MAX_BOTS:
                raise SystemExit(f"En fazla {MAX_BOTS} ozel bot. Birinin ozel_*.json dosyasini silin.")
            names.append(choice)
    return names


def step(state, name, hourly, now, cfg=CFG):
    """hourly: {sembol: hacimli 1 saatlik mumlar}"""
    current = {}

    def fetch(market, symbol):
        current["rows"] = lab.resample(hourly.get(symbol, []))
        return [r[:5] for r in hourly.get(symbol, [])]

    def analyze(closed, _):
        if len(closed) < lab.WARMUP:
            return {"action": "HOLD", "atr": 0.0, "score": 0.0}
        last = closed[-1][0]
        rows = [r for r in current["rows"] if r[0] <= last][-strategy.WINDOW:]
        volatility = strategy.atr(rows)
        action = lab.STRATEGIES[name](rows) if volatility > 0 else "HOLD"
        return {"action": action, "atr": volatility, "score": 0.0}

    def veto(state, symbol, market, price, atr, now):
        return guards.discipline(state, now) or guards.critic(market, price, atr, cfg)

    original = bot.strategy
    bot.strategy = SimpleNamespace(analyze=analyze)  # yalnizca bu tur icin
    try:
        before, count = set(state["positions"]), len(state["trades"])
        bot.run_once(state, fetch, now, cfg, veto)
    finally:
        bot.strategy = original
    events = [f"SATIS {t['symbol']} K/Z {t['pnl']:+.2f} $ ({t['reason']})" for t in state["trades"][count:]]
    events += [f"ALIS {s} fiyat {p['entry']:.5g}" for s, p in state["positions"].items() if s not in before]
    return events


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    existing = [os.path.basename(p)[5:-5] for p in sorted(glob.glob("ozel_*.json"))]
    names = selected(os.environ.get("STRATEGY", "").strip(), existing)
    messages = []
    if names:
        hourly = {symbol: lab.fetch(symbol) for _, symbol in CFG.symbols}
        if not any(hourly.values()):
            raise SystemExit("Hicbir sembol icin veri alinamadi")
        for name in names:
            state = broker.load(path_of(name), CFG)
            events = step(state, name, hourly, time.time(), replace(CFG, state_file=path_of(name)))
            latest = {s: rows[-1][0] if rows else None for s, rows in hourly.items()}
            events += alerts.warnings(state, latest, CFG.symbols, time.time())
            broker.save(state, path_of(name))
            text = "\n".join([f"KENDI BOTUN: {name} (SANAL)", *events,
                              f"Sanal bakiye: {broker.equity(state):.2f} $",
                              f"Acik: {', '.join(state['positions']) or 'yok'}",
                              f"Kapanan islem: {len(state['trades'])}"])
            print(text)
            if events or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
                messages.append(text)
    else:
        print("Kurulu ozel bot yok; yalnizca panel guncellenecek.")
    panel.write()
    if messages:
        tracker.send("\n\n".join(messages)[:3900])


if __name__ == "__main__":
    alerts.run("Kendi botun", main)
