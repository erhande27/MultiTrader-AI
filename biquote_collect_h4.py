"""Accumulate BiQuote's completed XAUUSD H4 candles without placing orders."""
import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

BASE_URL = "https://biquote.io"
ENDPOINT = BASE_URL + "/api/XAUUSD/ohlc?interval=4h&limit=1000"
DEFAULT_PATH = Path("data/biquote_xauusd_h4.json")
MIN_REQUIRED = 220
CANDLE_SECONDS = 4 * 60 * 60


def fetch_payload():
    request = Request(ENDPOINT, headers={"Accept": "application/json"}, method="GET")
    with urlopen(request, timeout=20) as response:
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
    incoming = normalize_closed_bars(fetch_payload())
    existing = load_existing(path)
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
        "bars": merged,
    }
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")

    print("Mode: READ ONLY - NO ORDERS")
    print("BiQuote H4 bars in current API window:", len(incoming))
    print("Unique closed H4 bars stored:", len(merged))
    print("First stored candle:", merged[0]["openTime"])
    print("Latest stored candle:", merged[-1]["openTime"])
    print("220-candle strategy gate:", "READY" if len(merged) >= MIN_REQUIRED else "NOT READY")
    print("Additional unique candles needed:", max(0, MIN_REQUIRED - len(merged)))
    return len(merged)


if __name__ == "__main__":
    collect(Path(os.environ.get("BIQUOTE_H4_HISTORY_PATH", str(DEFAULT_PATH))))
