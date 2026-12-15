"""Independent, fail-closed paper stop/target watcher.

This is a polling simulation, NOT an exchange-hosted protective order. For live
trading, stops must be placed and confirmed at the broker/exchange itself.
"""
import logging
import math
import time

import broker
from config import CONFIG, for_market

log = logging.getLogger(__name__)
MAX_QUOTE_AGE_SECONDS = 120
MAX_FUTURE_SKEW_SECONDS = 30


def _valid_quote(quote, now, max_age):
    if not isinstance(quote, dict):
        return False
    try:
        timestamp = float(quote["timestamp"])
        price = float(quote["price"])
        high = float(quote.get("high", price))
        low = float(quote.get("low", price))
        opening = float(quote.get("open", price))
    except (KeyError, TypeError, ValueError):
        return False
    values = (timestamp, price, high, low, opening)
    if not all(math.isfinite(v) and v > 0 for v in values):
        return False
    if low > min(opening, price) or high < max(opening, price) or low > high:
        return False
    return -MAX_FUTURE_SKEW_SECONDS <= now - timestamp <= max_age


def check_positions(state, quote_fetch, market_by_symbol, now=None,
                    max_age=MAX_QUOTE_AGE_SECONDS, cfg=None):
    """Check every open position; return health=False if any quote is stale.

    Stop takes priority if stop and target were both touched within one
    one-minute candle. Gaps are filled at the worse observed opening/current
    price. The caller must persist state after this function returns.
    """
    now = time.time() if now is None else now
    healthy = True
    checked = []
    for symbol in list(state["positions"]):
        market = market_by_symbol.get(symbol)
        if market is None:
            log.error("STOP WATCH: %s icin piyasa eslesmesi yok", symbol)
            healthy = False
            continue
        try:
            quote = quote_fetch(market, symbol)
        except Exception:
            log.exception("STOP WATCH: %s fiyat sorgusu hata verdi", symbol)
            healthy = False
            continue
        if not _valid_quote(quote, now, max_age):
            log.error("STOP WATCH: %s fiyat verisi gecersiz/eski; pozisyon kapatilamadi, yeni alimlar durdurulmali", symbol)
            healthy = False
            continue

        p = state["positions"][symbol]
        price = float(quote["price"])
        opening = float(quote.get("open", price))
        high = float(quote.get("high", price))
        low = float(quote.get("low", price))
        p["last_price"] = price
        hit = None
        if low <= p["stop"]:
            hit = (min(opening, p["stop"], price), "STOP")
        elif high >= p["target"]:
            hit = (max(opening, p["target"], price), "KAR_AL")

        if hit:
            trade = broker.sell(
                state, symbol, hit[0], hit[1], int(now),
                for_market(cfg or CONFIG, market))
            # Block re-entry for the remainder of the hourly candle that
            # produced this quote. bot.run_once compares completed candle
            # timestamps against this cooldown before considering new buys.
            state["cooldown"][symbol] = max(
                state["cooldown"].get(symbol, 0),
                int(quote["timestamp"]) + 1)
            log.warning("STOP WATCH: %s %s tetiklendi | fiyat %.8f | PnL %.2f USD",
                        symbol, hit[1], hit[0], trade["pnl"])
        checked.append(symbol)
    return {"healthy": healthy, "checked": checked,
            "open_positions": list(state["positions"])}
