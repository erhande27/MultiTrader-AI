"""
HABER + PIYASA ISTIHBARAT EKIBI (yalnizca SANAL islem).
Haberci -> Haber analizcisi -> Teknik piyasa analizcisi -> Elestirmen -> Butceci.
Kaynaklar hizli ve paralel okunur; kararlar denetlenebilir ve paper-only.
"""
import logging
import os
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace

import alerts
import broker
import guards
import market_data
import news
import paper
import strategy
import tracker
from config import for_market

CFG = replace(paper.CFG, state_file="newsteam_state.json")

GENERAL_FEEDS = (
    "https://feeds.bbci.co.uk/news/business/rss.xml",
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://www.federalreserve.gov/feeds/press_all.xml",
)

GOOD = re.compile(
    r"\b(surge|surges|rally|rallies|upgrade|upgraded|beats|record high|approval|approved|"
    r"partnership|rate cut|soars|gains|profit rises|raises guidance)\b", re.IGNORECASE)
CRISIS = re.compile(
    r"\b(market crash|stocks plunge|markets plunge|financial crisis|bank collapse|"
    r"banking crisis|emergency rate|global sell-off|declares war|invasion|default)\b",
    re.IGNORECASE)


def download(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "MultiTraderAI/1.0 (market news reader)"})
    with urllib.request.urlopen(request, timeout=8) as response:
        return response.read(1_000_000)


def collect(symbols, now, get_symbol=news.download, get_general=download):
    """Return (macro headlines, successful macro sources, {symbol: headlines|None})."""
    general, sources, per_symbol = [], 0, {}
    jobs = {}
    with ThreadPoolExecutor(max_workers=min(16, len(symbols) + len(GENERAL_FEEDS))) as pool:
        for url in GENERAL_FEEDS:
            jobs[pool.submit(get_general, url)] = ("general", url)
        for symbol in symbols:
            jobs[pool.submit(get_symbol, symbol)] = ("symbol", symbol)
        for future in as_completed(jobs):
            kind, key = jobs[future]
            try:
                titles = news.parse(future.result(), now)
                if kind == "general":
                    general.extend(titles)
                    sources += 1
                else:
                    per_symbol[key] = titles
            except Exception as error:
                if kind == "general":
                    logging.warning("Genel haber kaynagi okunamadi: %s (%s)", key, error)
                else:
                    logging.warning("%s haber akisi okunamadi: %s", key, error)
                    per_symbol[key] = None
    return sorted(set(general)), sources, per_symbol


def _unique_headlines(titles):
    """Deduplicate headlines case-insensitively across independent RSS feeds."""
    unique = {}
    for title in titles:
        cleaned = " ".join(title.split())
        key = cleaned.casefold()
        if key:
            unique.setdefault(key, cleaned)
    return list(unique.values())


def analyze(titles):
    """Distinct headlines and weighted sentiment; one repeated headline is not consensus."""
    if titles is None:
        return {"mood": "YOK", "bad": [], "good": [], "score": 0, "confidence": 0}
    unique = sorted(_unique_headlines(titles))
    bad = [title for title in unique if news.PATTERN.search(title)]
    good = [title for title in unique if GOOD.search(title) and title not in bad]
    score = len(good) - 2 * len(bad)
    mood = "NOTR"
    if len(bad) >= 2 and len(bad) > len(good):
        mood = "OLUMSUZ"
    elif len(good) >= 2 and len(good) > len(bad):
        mood = "OLUMLU"
    confidence = min(100, abs(score) * 20 + max(len(bad), len(good)) * 5)
    return {"mood": mood, "bad": bad[:5], "good": good[:5],
            "score": score, "confidence": confidence}


def analyze_market(candles):
    """Use only closed OHLC candles; no future data and no order placement."""
    if not candles or len(candles) < 220:
        return {"regime": "VERI_YETERSIZ", "momentum_pct": 0.0,
                "volatility_pct": 0.0, "rsi": 0.0}
    window = candles[-400:]
    closes = [row[4] for row in window]
    close = closes[-1]
    fast, slow, long = (strategy.ema(closes, period) for period in (20, 50, 200))
    volatility = strategy.atr(window)
    strength = strategy.rsi(closes)
    momentum = (close / closes[-7] - 1) * 100 if closes[-7] else 0.0
    if close > long and fast > slow:
        regime = "YUKARI"
    elif close < long or fast < slow:
        regime = "ASAGI"
    else:
        regime = "YATAY"
    return {"regime": regime, "momentum_pct": round(momentum, 3),
            "volatility_pct": round(volatility / close * 100, 3),
            "rsi": round(strength, 1)}


def budget(general, sources):
    """Macro risk throttle; positive headlines never increase risk above baseline."""
    hits = _unique_headlines(title for title in general if CRISIS.search(title))
    if len(hits) >= 3:
        return "ALARM", 0.0
    if hits or sources == 0:
        return "DIKKAT", 0.5
    return "NORMAL", 1.0


def make_veto(reports, state_of_market, rejected, cfg, market_reports=None):
    market_reports = market_reports if market_reports is not None else {}

    def veto(state, symbol, market, price, atr, now):
        mood = reports[symbol]["mood"]
        reason = guards.discipline(state, now) or guards.critic(market, price, atr, cfg)
        technical = market_reports.get(symbol, {})
        if not reason and technical.get("regime") == "ASAGI":
            reason = "piyasa analizcisi asagi trend teyidi verdi"
        if not reason and state_of_market == "ALARM":
            reason = "genel piyasa/makro alarmi"
        if not reason and mood == "YOK":
            reason = "haber alinamadi, teyitsiz alim yok"
        if not reason and mood == "OLUMSUZ":
            reason = "olumsuz haber: " + " | ".join(reports[symbol]["bad"][:2])
        if reason:
            rejected.append(f"BEKLE {symbol}: {reason}")
        return reason
    return veto


def alarm(state, reports, data, now, cfg):
    """News and price must both confirm; a headline alone never forces a sale."""
    events = []
    markets = {symbol: market for market, symbol in cfg.symbols}
    for symbol, position in list(state["positions"].items()):
        candles = data.get(symbol)
        if not candles or now - candles[-1][0] > cfg.max_data_age_candles * cfg.timeframe_seconds:
            continue
        price = candles[-1][4]
        halfway = position["entry"] - 0.5 * (position["entry"] - position["stop"])
        if (len(reports[symbol]["bad"]) >= 3
                and reports[symbol]["mood"] == "OLUMSUZ" and price <= halfway):
            trade = broker.sell(state, symbol, price, "HABER_ALARMI", int(now),
                                for_market(cfg, markets[symbol]))
            state["cooldown"][symbol] = candles[-1][0]
            events.append(f"SATIS {symbol} K/Z {trade['pnl']:+.2f} $ (HABER_ALARMI)")
    return events


def cycle(state, fetch, collected, now, cfg=CFG):
    general, sources, per_symbol = collected
    reports = {symbol: analyze(per_symbol.get(symbol)) for _, symbol in cfg.symbols}
    market_reports, raw_data, rejected = {}, {}, []
    market_state, factor = budget(general, sources)
    run_cfg = replace(cfg, risk_per_trade=cfg.risk_per_trade * factor)

    def cached(market, symbol):
        raw_data[symbol] = fetch(market, symbol)
        candles = market_data.resample(raw_data[symbol], cfg.timeframe_seconds, market)
        closed = [candle for candle in candles
                  if candle[0] + cfg.timeframe_seconds <= now]
        market_reports[symbol] = analyze_market(closed)
        return raw_data[symbol]

    result, events = paper.step(
        state, cached, now, run_cfg,
        make_veto(reports, market_state, rejected, run_cfg, market_reports))
    markets = {symbol: market for market, symbol in cfg.symbols}
    closed_data = market_data_view(raw_data, cfg, markets)
    events += alarm(state, reports, closed_data, now, cfg)
    result.update(bakiye=round(broker.equity(state), 2), acik=list(state["positions"]),
                  islem_sayisi=len(state["trades"]))
    negative = [symbol for symbol, report in reports.items() if report["mood"] == "OLUMSUZ"]
    positive = [symbol for symbol, report in reports.items() if report["mood"] == "OLUMLU"]
    read = sum(report["mood"] != "YOK" for report in reports.values())
    regimes = [f"{symbol}:{report['regime']}" for symbol, report in market_reports.items()]
    report_text = (paper.summary(result)
                   + f"\nMakro durum: {market_state} (kaynak {sources}/{len(GENERAL_FEEDS)}, {len(general)} baslik)"
                   + f"\nHaber akisi: {read}/{len(reports)} sembol okundu"
                   + f"\nOlumlu: {', '.join(positive) or 'yok'} | Olumsuz: {', '.join(negative) or 'yok'}"
                   + f"\nTeknik analiz: {', '.join(regimes) or 'veri yok'}")
    if state["halted"]:
        report_text += "\nDIKKAT: %5 dusus kilidi aktif."
    return events, rejected, report_text


def market_data_view(data, cfg, market_by_symbol):
    return {
        symbol: market_data.resample(
            candles, cfg.timeframe_seconds, market_by_symbol[symbol])
        for symbol, candles in data.items()
    }


def comparison():
    if not os.path.exists(paper.CFG.state_file):
        return ""
    return f"\nKiyas - duz al-sat botu: {broker.equity(broker.load(paper.CFG.state_file)):.2f} $"


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    now = time.time()
    symbols = [symbol for _, symbol in CFG.symbols]
    market_cache, latest = {}, {}

    # Start news and market downloads together; each market request runs in parallel.
    with ThreadPoolExecutor(max_workers=len(CFG.symbols) + 1) as pool:
        news_future = pool.submit(collect, symbols, now)
        market_futures = {
            pool.submit(market_data.fetch, market, symbol, 1000): symbol
            for market, symbol in CFG.symbols
        }
        for future in as_completed(market_futures):
            symbol = market_futures[future]
            try:
                candles = future.result()
            except Exception as error:
                logging.warning("%s fiyat verisi alinamadi: %s", symbol, error)
                candles = []
            market_cache[symbol] = candles
            latest[symbol] = candles[-1][0] if candles else None
        collected = news_future.result()

    def fetch(market, symbol):
        return market_cache.get(symbol, [])

    state = broker.load(CFG.state_file, CFG)
    events, rejected, report_text = cycle(state, fetch, collected, now)
    if not any(market_cache.values()):
        raise SystemExit("Hicbir sembol icin veri alinamadi")
    events += alerts.warnings(state, latest, CFG.symbols, now)
    broker.save(state, CFG.state_file)
    full = "\n".join(["HABER + PIYASA ISTIHBARAT EKIBI (SANAL)", *events,
                      report_text + comparison(), *rejected])
    print(full)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(full.replace("\n", "\n\n") + "\n")
    if events or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        tracker.send(full[:3900])


if __name__ == "__main__":
    alerts.run("Haber ve piyasa istihbarat ekibi", main)
