"""Kraken public spot OHLC adapter.

No API key is used. Access is disabled by default because Kraken requires prior
permission for certain non-personal commercial uses of public API data.
"""
from datetime import datetime, timezone
import math
import os
import re
import httpx

BASE_URL = "https://api.kraken.com/0/public/OHLC"
ALLOWED_INTERVALS = {1, 5, 15, 30, 60, 240, 1440, 10080, 21600}
PAIR_RE = re.compile(r"^[A-Za-z0-9./_-]{3,32}$")
AUTHORIZATION_REFERENCE = "https://docs-legacy.kraken.com/api/docs/guides/global-intro/"


def kraken_data_authorized() -> bool:
    return os.getenv("GTSI_KRAKEN_DATA_AUTHORIZED", "").strip().lower() == "true"


def fetch_kraken_ohlc(pair: str, interval: int = 60, since: int | None = None, client=None) -> dict:
    if not kraken_data_authorized():
        raise PermissionError(
            "Kraken public market data is disabled. Confirm applicable permission/terms "
            "and set GTSI_KRAKEN_DATA_AUTHORIZED=true only after authorization."
        )
    if not isinstance(pair, str) or not PAIR_RE.fullmatch(pair):
        raise ValueError("pair must be a valid Kraken spot pair identifier.")
    if isinstance(interval, bool) or not isinstance(interval, int) or interval not in ALLOWED_INTERVALS:
        raise ValueError("Unsupported Kraken OHLC interval.")
    if since is not None and (isinstance(since, bool) or not isinstance(since, int) or since < 0):
        raise ValueError("since must be a non-negative Unix timestamp.")

    params = {"pair": pair, "interval": interval, "assetVersion": 1}
    if since is not None:
        params["since"] = since
    owns_client = client is None
    http = client or httpx.Client(timeout=15.0, follow_redirects=False)
    try:
        response = http.get(BASE_URL, params=params)
        response.raise_for_status()
        payload = response.json()
    finally:
        if owns_client:
            http.close()

    if not isinstance(payload, dict) or payload.get("error") != [] or not isinstance(payload.get("result"), dict):
        raise RuntimeError("Kraken returned an invalid OHLC response.")
    result = payload["result"]
    last = result.get("last")
    keys = [key for key in result if key != "last"]
    if len(keys) != 1 or not isinstance(result.get(keys[0]), list):
        raise RuntimeError("Kraken OHLC response did not contain exactly one pair series.")
    raw_rows = result[keys[0]]
    if len(raw_rows) > 721:
        raise RuntimeError("Kraken OHLC response exceeded the documented row limit.")

    bars = []
    previous_ts = None
    for row in raw_rows:
        if not isinstance(row, list) or len(row) < 8:
            raise RuntimeError("Kraken returned a malformed OHLC row.")
        try:
            ts = int(row[0])
            o, h, low, close, vwap, volume = [float(x) for x in row[1:7]]
            trades = int(row[7])
        except (TypeError, ValueError, OverflowError):
            raise RuntimeError("Kraken returned non-numeric OHLC values.")
        if (ts < 0 or (previous_ts is not None and ts <= previous_ts)
                or not all(math.isfinite(x) for x in (o, h, low, close, vwap, volume))
                or min(o, h, low, close) <= 0 or volume < 0 or trades < 0
                or h < max(o, close, low) or low > min(o, close, h)):
            raise RuntimeError("Kraken returned invalid or non-chronological OHLC values.")
        previous_ts = ts
        try:
            stamp = datetime.fromtimestamp(ts, timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            raise RuntimeError("Kraken returned an out-of-range candle timestamp.")
        bars.append({
            "timestamp": stamp,
            "open": o, "high": h, "low": low, "close": close,
            "volume": volume, "vwap": vwap, "trade_count": trades,
            "no_trades": trades == 0,
        })

    # Kraken always appends the currently forming candle. Never feed it to backtests.
    forming_candle_removed = bool(bars)
    if bars:
        bars = bars[:-1]

    return {
        "provider": "Kraken Spot public OHLC",
        "pair": pair,
        "interval_minutes": interval,
        "bars": bars,
        "bar_count": len(bars),
        "provider_last_cursor": last,
        "forming_candle_removed": forming_candle_removed,
        "authorization_reference": AUTHORIZATION_REFERENCE,
        "api_key_required": False,
        "market": "crypto",
        "venue": "Kraken",
        "market_type": "spot",
        "backtest_eligible": False,
        "execution_cost_eligible": False,
        "limitations": [
            "Kraken returns at most 720 committed candles plus one forming candle; older data cannot be fetched through this endpoint.",
            "Only Kraken-listed spot pairs are covered; this is not global crypto coverage or derivatives/perpetual data.",
            "This OHLC endpoint does not provide historical executable bid/ask, fees, slippage, order-book depth, funding, margin, or liquidation evidence.",
            "A no-trade interval is represented by zero trades and must not be mistaken for traded liquidity.",
            "Data remains research-only and cannot complete a market simulation.",
        ],
    }
