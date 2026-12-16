"""Run isolated, identical walk-forward/holdout research per asset class.

This is diagnostic only: it does not change live-paper symbols or enable trading.
"""
import logging

import market_data
import research
from config import CONFIG


def asset_class(market, symbol):
    """Normalize provider labels into the economic asset class."""
    if market == "crypto" or (market == "yahoo" and symbol.upper().endswith("-USD")):
        return "crypto"
    if market == "stock":
        return "stocks"
    if market == "forex":
        return "forex"
    return market


def collect():
    """Fetch each configured symbol once and return eligible data by asset class."""
    grouped = {"crypto": {}, "stocks": {}, "forex": {}}
    skipped = []
    for market, symbol in CONFIG.symbols:
        candles = market_data.fetch(market, symbol, 20000)
        if len(candles) <= 2000:
            skipped.append((symbol, len(candles)))
            continue
        category = asset_class(market, symbol)
        grouped.setdefault(category, {})[symbol] = (market, candles)
    return grouped, skipped


def report():
    grouped, skipped = collect()
    lines = [
        "AYRI PIYASA TESTI — her varlik sinifi bagimsiz 1.000 USD sanal portfoy",
        "Ayni research.py secim kurallari ve dokunulmamis holdout kullanilir.",
        "Bu rapor tek basina gercek para kullanimi icin onay degildir.",
    ]
    if skipped:
        lines.append("Yetersiz veri nedeniyle atlananlar:")
        lines.extend(f"  {symbol}: {count} mum" for symbol, count in skipped)

    tested = 0
    for category in ("crypto", "stocks", "forex"):
        data = grouped.get(category, {})
        lines.append("")
        lines.append(f"===== {category.upper()} ({len(data)} sembol) =====")
        if not data:
            lines.append("Test edilemedi: yeterli tarihsel veri yok.")
            continue
        tested += 1
        lines.append(research.report(data))

    if tested == 0:
        lines.append("SONUC: Hicbir varlik sinifi yeterli veri saglamadi.")
    lines.append("")
    lines.append("NOT: Siniflar ayri ayri test edilir; getiriler birlestirilmez ve")
    lines.append("bir sinifin olumlu sonucu diger sinifin zararini gizleyemez.")
    return "\\n".join(lines)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    print(report())
