"""
HABER EKIBI: ucuncu bot, ayri 1000 $ SANAL hesap. Gercek emir gondermez.
Haberci -> Analizci -> Elestirmen -> Butceci -> Risk/Islemci, ayrica Alarmci.
Analiz anahtar kelime sayimidir, yapay zeka degildir; yanilabilir.
"""
import logging
import os
import re
import time
import urllib.request
from dataclasses import replace

import alerts
import broker
import guards
import market_data
import news
import paper
import tracker
from config import for_market

CFG = replace(paper.CFG, state_file="newsteam_state.json")

GENERAL_FEEDS = (
    "https://feeds.bbci.co.uk/news/business/rss.xml",
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://www.federalreserve.gov/feeds/press_all.xml",
)


def words(*items):
    return re.compile(r"\b(" + "|".join(items) + r")\b", re.IGNORECASE)


GOOD = words("surge", "surges", "rally", "rallies", "upgrade", "upgraded", "beats", "record high",
             "approval", "approved", "partnership", "rate cut", "soars", "gains")
CRISIS = words("market crash", "stocks plunge", "markets plunge", "financial crisis", "bank collapse",
               "banking crisis", "emergency rate", "global sell-off", "declares war", "invasion")


# 1) HABERCI
def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(1_000_000)


def collect(symbols, now, get_symbol=news.download, get_general=download):
    """(genel basliklar, okunan genel kaynak, {sembol: basliklar veya None})."""
    general, sources = [], 0
    for url in GENERAL_FEEDS:
        try:
            general += news.parse(get_general(url), now)
            sources += 1
        except Exception:
            logging.warning("Genel haber kaynagi okunamadi: %s", url)
    per_symbol = {}
    for symbol in symbols:
        try:
            per_symbol[symbol] = news.parse(get_symbol(symbol), now)
        except Exception:
            per_symbol[symbol] = None
    return sorted(set(general)), sources, per_symbol


# 2) ANALIZCI + 3) ELESTIRMEN
def analyze(titles):
    """OLUMSUZ / OLUMLU / NOTR / YOK. Karar icin en az 2 farkli baslik gerekir."""
    if titles is None:
        return {"mood": "YOK", "bad": [], "good": []}
    unique = sorted(set(titles))
    bad = [t for t in unique if news.PATTERN.search(t)]
    good = [t for t in unique if GOOD.search(t) and t not in bad]
    mood = "NOTR"
    if len(bad) >= 2 and len(bad) > len(good):
        mood = "OLUMSUZ"
    elif len(good) >= 2 and len(good) > len(bad):
        mood = "OLUMLU"
    return {"mood": mood, "bad": bad, "good": good}


# 4) BUTCECI
def budget(general, sources):
    """(durum, risk carpani)."""
    hits = [t for t in general if CRISIS.search(t)]
    if len(hits) >= 3:
        return "ALARM", 0.0
    if hits or sources == 0:
        return "DIKKAT", 0.5
    return "NORMAL", 1.0


def make_veto(reports, state_of_market, rejected, cfg):
    def veto(state, symbol, market, price, atr, now):
        mood = reports[symbol]["mood"]
        reason = guards.discipline(state, now) or guards.critic(market, price, atr, cfg)
        if not reason and state_of_market == "ALARM":
            reason = "genel piyasa/siyaset alarmi"
        if not reason and mood == "YOK":
            reason = "haber alinamadi"
        if not reason and mood == "OLUMSUZ":
            reason = "olumsuz haber: " + " | ".join(reports[symbol]["bad"][:2])
        if reason:
            rejected.append(f"BEKLE {symbol}: {reason}")
        return reason
    return veto


# 5) ALARMCI
def alarm(state, reports, data, now, cfg):
    """Haber VE fiyat birlikte kotulesirse satar; tek basina haber yetmez."""
    events = []
    markets = {s: m for m, s in cfg.symbols}
    for symbol, p in list(state["positions"].items()):
        candles = data.get(symbol)
        if not candles or now - candles[-1][0] > cfg.max_data_age_candles * cfg.timeframe_seconds:
            continue
        price = candles[-1][4]
        halfway = p["entry"] - 0.5 * (p["entry"] - p["stop"])
        if len(reports[symbol]["bad"]) >= 3 and reports[symbol]["mood"] == "OLUMSUZ" and price <= halfway:
            t = broker.sell(state, symbol, price, "HABER_ALARMI", int(now), for_market(cfg, markets[symbol]))
            state["cooldown"][symbol] = candles[-1][0]
            events.append(f"SATIS {symbol} K/Z {t['pnl']:+.2f} $ (HABER_ALARMI)")
    return events


def cycle(state, fetch, collected, now, cfg=CFG):
    general, sources, per_symbol = collected
    reports = {s: analyze(per_symbol.get(s)) for _, s in cfg.symbols}
    market_state, factor = budget(general, sources)
    run_cfg = replace(cfg, risk_per_trade=cfg.risk_per_trade * factor)
    data, rejected = {}, []

    def cached(market, symbol):
        data[symbol] = fetch(market, symbol)
        return data[symbol]

    result, events = paper.step(state, cached, now, run_cfg, make_veto(reports, market_state, rejected, run_cfg))
    events += alarm(state, reports, market_data_view(data, cfg), now, cfg)
    result.update(bakiye=round(broker.equity(state), 2), acik=list(state["positions"]),
                  islem_sayisi=len(state["trades"]))
    negative = [s for s, r in reports.items() if r["mood"] == "OLUMSUZ"]
    positive = [s for s, r in reports.items() if r["mood"] == "OLUMLU"]
    read = sum(r["mood"] != "YOK" for r in reports.values())
    text = (paper.summary(result)
            + f"\nPiyasa durumu: {market_state} (genel kaynak {sources}/{len(GENERAL_FEEDS)}, {len(general)} baslik)"
            + f"\nSembol haberi: {read}/{len(reports)} okundu"
            + f"\nOlumlu: {', '.join(positive) or 'yok'}\nOlumsuz: {', '.join(negative) or 'yok'}")
    if state["halted"]:
        text += "\nDIKKAT: %5 dusus kilidi aktif."
    return events, rejected, text


def market_data_view(data, cfg):
    return {s: market_data.resample(c, cfg.timeframe_seconds) for s, c in data.items()}


def comparison():
    if not os.path.exists(paper.CFG.state_file):
        return ""
    return f"\nKiyas - duz al-sat botu: {broker.equity(broker.load(paper.CFG.state_file)):.2f} $"


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    now = time.time()
    received, latest = [], {}

    def fetch(market, symbol):
        candles = market_data.fetch(market, symbol, 1000)
        received.append(bool(candles))
        latest[symbol] = candles[-1][0] if candles else None
        return candles

    state = broker.load(CFG.state_file, CFG)
    collected = collect([s for _, s in CFG.symbols], now)
    events, rejected, text = cycle(state, fetch, collected, now)
    if not any(received):
        raise SystemExit("Hicbir sembol icin veri alinamadi")
    events += alerts.warnings(state, latest, CFG.symbols, now)
    broker.save(state, CFG.state_file)
    full = "\n".join(["HABER EKIBI (SANAL)", *events, text + comparison(), *rejected])
    print(full)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(full.replace("\n", "\n\n") + "\n")
    if events or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        tracker.send(full[:3900])


if __name__ == "__main__":
    alerts.run("Haber ekibi", main)
