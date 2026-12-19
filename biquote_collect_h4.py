"""Accumulate completed BiQuote XAUUSD H4 candles without placing orders."""
import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://biquote.io"
ENDPOINT = BASE_URL + "/api/XAUUSD/ohlc"
DEFAULT_PATH = Path("data/biquote_xauusd_h4.json")
MIN_REQUIRED = 220
OOS_BARS_REQUIRED = 3 * 20
TARGET_HISTORY_BARS = MIN_REQUIRED + OOS_BARS_REQUIRED
CANDLE_SECONDS = 4 * 60 * 60
BACKFILL_LOOKBACK_DAYS = 45


def fetch_payload(start=None, end=None):
    """Fetch the latest window, or a bounded historical range when supplied."""
    params = {"interval": "4h", "limit": 1000}
    if start is not None:
        params["from"] = start
    if end is not None:
        params["to"] = end
    url = ENDPOINT + "?" + urlencode(params)
    request = Request(url, headers={"Accept": "application/json"}, method="GET")
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def normalize_closed_bars(payload, now=None):
    """Keep only candles explicitly closed or whose full H4 interval has elapsed."""
    if not isinstance(payload, dict) or payload.get("symbol") not in (None, "XAUUSD"):
        raise ValueError("Unexpected BiQuote OHLC response")
    raw = payload.get("bars")
    if not isinstance(raw, list):
        raise ValueError("BiQuote OHLC response has no bars list")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    bars = {}
    for bar in raw:
        if not isinstance(bar, dict):
            raise ValueError("Invalid OHLC bar")
        timestamp = bar.get("openTime")
        if not isinstance(timestamp, str):
            raise ValueError("OHLC bar has no openTime")
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("OHLC timestamp must include timezone")
        parsed = parsed.astimezone(timezone.utc)
        if bar.get("isOpen") is True or parsed + timedelta(seconds=CANDLE_SECONDS) > now.astimezone(timezone.utc):
            continue
        values = {name: float(bar[name]) for name in ("open", "high", "low", "close")}
        if not all(math.isfinite(value) and value > 0 for value in values.values()):
            raise ValueError("OHLC prices must be finite and positive")
        if values["low"] > min(values["open"], values["close"]):
            raise ValueError("OHLC low is invalid")
        if values["high"] < max(values["open"], values["close"]):
            raise ValueError("OHLC high is invalid")
        if values["low"] > values["high"]:
            raise ValueError("OHLC range is invalid")
        normalized = {
            "openTime": parsed.isoformat().replace("+00:00", "Z"),
            **values,
        }
        for optional in ("volume", "tickVolume"):
            if optional in bar:
                normalized[optional] = bar[optional]
        bars[normalized["openTime"]] = normalized

    return [bars[key] for key in sorted(bars)]


def merge_history(existing, incoming, keep=1000):
    merged = {}
    for bar in existing + incoming:
        merged[bar["openTime"]] = bar
    return [merged[key] for key in sorted(merged)][-keep:]


def load_existing(path):
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("symbol") != "XAUUSD" or payload.get("interval") != "4h":
        raise ValueError("Existing history file has unexpected metadata")
    bars = payload.get("bars")
    if not isinstance(bars, list):
        raise ValueError("Existing history file has no bars list")
    return normalize_closed_bars({"symbol": "XAUUSD", "bars": bars})


def collect(path=DEFAULT_PATH):
    existing = load_existing(path)
    incoming = normalize_closed_bars(fetch_payload())
    historical_count = 0

    # The normal H4 endpoint is documented as a rolling 180-bar window.
    # Ask for a bounded range before the oldest stored candle so an API that
    # retains older MT5/bootstrap data can extend the history. If the provider
    # has no older records, the range returns no additional bars and the gate
    # remains closed; we never fabricate candles or substitute another feed.
    # On the first run there may be no saved file yet. In that case use
    # the oldest candle from the live 180-bar response as the backfill anchor.
    anchor_history = existing or incoming
    if anchor_history and len(existing) < TARGET_HISTORY_BARS:
        oldest = datetime.fromisoformat(anchor_history[0]["openTime"].replace("Z", "+00:00"))
        range_end = oldest - timedelta(seconds=1)
        range_start = oldest - timedelta(days=BACKFILL_LOOKBACK_DAYS)
        historical_payload = fetch_payload(
            start=range_start.isoformat().replace("+00:00", "Z"),
            end=range_end.isoformat().replace("+00:00", "Z"),
        )
        historical = normalize_closed_bars(historical_payload)
        historical = [
            bar for bar in historical
            if range_start <= datetime.fromisoformat(bar["openTime"].replace("Z", "+00:00")) <= range_end
        ]
        historical_count = len(historical)
        incoming = historical + incoming

    previous_updated_at = None
    if path.exists():
        previous_document = json.loads(path.read_text(encoding="utf-8"))
        previous_updated_at = previous_document.get("updated_at")
    merged = merge_history(existing, incoming)
    history_changed = merged != existing
    if not merged:
        raise RuntimeError("BiQuote returned no completed H4 candles")

    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "symbol": "XAUUSD",
        "interval": "4h",
        "price_basis": "mid",
        "provider": "BiQuote",
        "updated_at": (
            datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            if history_changed or not previous_updated_at else previous_updated_at
        ),
        "minimum_required_bars": MIN_REQUIRED,
        "target_history_bars": TARGET_HISTORY_BARS,
        "bars": merged,
    }
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")

    print("Mode: READ ONLY - NO ORDERS")
    print("BiQuote H4 bars in current API window:", len(incoming) - historical_count)
    print("Historical range bars returned:", historical_count)
    print("Unique closed H4 bars stored:", len(merged))
    print("First stored candle:", merged[0]["openTime"])
    print("Latest stored candle:", merged[-1]["openTime"])
    print("220-candle strategy gate:", "READY" if len(merged) >= MIN_REQUIRED else "NOT READY")
    print("280-candle walk-forward data gate:", "READY" if len(merged) >= TARGET_HISTORY_BARS else "NOT READY")
    print("Additional unique candles needed:", max(0, TARGET_HISTORY_BARS - len(merged)))
    return len(merged)


if __name__ == "__main__":
    collect(Path(os.environ.get("BIQUOTE_H4_HISTORY_PATH", str(DEFAULT_PATH))))
