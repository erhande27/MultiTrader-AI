"""Read-only BiQuote XAUUSD quote, OHLC history and demo-account check."""
import json
import math
import os
import sys
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit, parse_qs

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")

from urllib.request import Request, urlopen

BASE_URL = "https://biquote.io"
OHLC_PATH = "/api/XAUUSD/ohlc?interval=4h&limit=1000"
ALLOWED_PATHS = (
    "/api/XAUUSD",
    "/api/demo/account",
    "/api/XAUUSD/ohlc",
)
ALLOWED_INTERVALS = {"1h", "4h", "1d"}
BREAKOUT_MIN_CANDLES = 220
HISTORY_FROM = "2025-01-01T00:00:00Z"


def historical_ohlc_path(interval="4h", start=HISTORY_FROM, end=None):
    """Request a documented date range; the API may still enforce rolling caps."""
    if interval not in ALLOWED_INTERVALS:
        raise ValueError("Unsupported OHLC interval")
    if end is None:
        end = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return "/api/XAUUSD/ohlc?" + urlencode({
        "interval": interval,
        "limit": 1000,
        "from": start,
        "to": end,
    })


def get_json(path, demo_key=None):
    parsed = urlsplit(path)
    if parsed.path not in ALLOWED_PATHS:
        raise ValueError("Endpoint not allowed")
    if parsed.path == "/api/XAUUSD/ohlc":
        params = parse_qs(parsed.query)
        if params.get("interval", [None])[0] not in ALLOWED_INTERVALS:
            raise ValueError("Only approved read-only XAUUSD intervals are allowed")
        if params.get("limit") != ["1000"]:
            raise ValueError("Only the approved OHLC limit is allowed")
        if set(params) - {"interval", "limit", "from", "to"}:
            raise ValueError("Unexpected OHLC query parameter")
    elif parsed.query:
        raise ValueError("Unexpected query parameters")

    headers = {"Accept": "application/json"}
    if demo_key is not None:
        headers["X-Demo-Key"] = demo_key

    request = Request(BASE_URL + path, headers=headers, method="GET")
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def closed_ohlc_bars(payload):
    """Validate BiQuote OHLC bars and exclude the still-forming candle."""
    if not isinstance(payload, dict) or not isinstance(payload.get("bars"), list):
        raise ValueError("Invalid BiQuote OHLC response: bars list missing")

    closed = []
    for bar in payload["bars"]:
        if not isinstance(bar, dict):
            raise ValueError("Invalid BiQuote OHLC bar")
        if bar.get("isOpen", False):
            continue

        required = ("openTime", "open", "high", "low", "close")
        if any(field not in bar for field in required):
            raise ValueError("Incomplete BiQuote OHLC bar")

        values = [float(bar[field]) for field in ("open", "high", "low", "close")]
        if not all(math.isfinite(value) and value > 0 for value in values):
            raise ValueError("Non-finite or non-positive OHLC value")

        opening, high, low, closing = values
        if low > min(opening, closing) or high < max(opening, closing) or low > high:
            raise ValueError("Invalid OHLC price range")

        closed.append(bar)

    return sorted(closed, key=lambda bar: bar["openTime"])


def describe_history(label, bars):
    print(f"{label} closed bars returned:", len(bars))
    if bars:
        print(f"{label} first closed bar:", bars[0]["openTime"])
        print(f"{label} latest closed bar:", bars[-1]["openTime"])


def main():
    key = os.environ.get("BIQUOTE_DEMO_KEY", "").strip()
    if not key:
        raise SystemExit("BIQUOTE_DEMO_KEY secret is missing")

    try:
        key.encode("latin-1")
    except UnicodeEncodeError as exc:
        bad_char = key[exc.start]
        raise SystemExit(
            f"Non-Latin-1 character at position {exc.start + 1}, "
            f"Unicode U+{ord(bad_char):04X}. Secret hidden."
        ) from None

    try:
        quote = get_json("/api/XAUUSD")
        histories = {
            interval: closed_ohlc_bars(get_json(historical_ohlc_path(interval)))
            for interval in ("1h", "4h", "1d")
        }
        account_result = get_json("/api/demo/account", key)
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code:
            raise SystemExit(f"BiQuote HTTP error: {code}") from None
        raise SystemExit(
            f"BiQuote read-only check failed: {type(exc).__name__}: {exc}"
        ) from None

    print("BIQUOTE READ-ONLY CHECK")
    print("Mode: READ ONLY")
    print("Instrument: XAUUSD")
    for field in ("bid", "ask", "mid", "timestamp", "source", "stale", "marketState"):
        if field in quote:
            print(f"quote.{field}: {quote[field]}")

    print("OHLC request: limit=1000 with from/to=2025-01-01T00:00:00Z to now")
    describe_history("H1", histories["1h"])
    describe_history("H4", histories["4h"])
    describe_history("D1", histories["1d"])

    h4_count = len(histories["4h"])
    print("Current breakout minimum H4 candles:", BREAKOUT_MIN_CANDLES)
    print("Current breakout history sufficient:", "YES" if h4_count >= BREAKOUT_MIN_CANDLES else "NO")
    if h4_count < BREAKOUT_MIN_CANDLES:
        print("Strategy integration remains disabled: insufficient closed H4 history.")

    # H1 bars can only be aggregated into H4 if all four constituent hours exist.
    h1_count = len(histories["1h"])
    print("Theoretical maximum H4 bars from returned H1 history:", h1_count // 4)
    if h1_count // 4 < BREAKOUT_MIN_CANDLES:
        print("H1 history also insufficient to build 220 H4 candles.")

    # D1 candles are reported for diagnostics only; they are never substituted for H4.
    print("D1 history is diagnostic only; it is not substituted into the H4 strategy.")
    account = account_result.get("account", account_result)
    print("Demo account: authenticated read successful.")
    print("No trading commands were sent.")


if __name__ == "__main__":
    main()
