"""BiQuote XAUUSD tick, OHLC and demo-account read-only check."""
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
BREAKOUT_MIN_CANDLES = 220
HISTORY_FROM = "2025-01-01T00:00:00Z"


def historical_ohlc_path(start=HISTORY_FROM, end=None):
    """Build a read-only H4 history request using BiQuote's documented date filters."""
    if end is None:
        end = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return "/api/XAUUSD/ohlc?" + urlencode({
        "interval": "4h",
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
        if params.get("interval") != ["4h"] or params.get("limit") != ["1000"]:
            raise ValueError("Only the approved read-only XAUUSD H4 request is allowed")
        if set(params) - {"interval", "limit", "from", "to"}:
            raise ValueError("Unexpected OHLC query parameter")
    elif parsed.query:
        raise ValueError("Unexpected query parameters")

    headers = {"Accept": "application/json"}
    if demo_key is not None:
        headers["X-Demo-Key"] = demo_key

    request = Request(
        BASE_URL + path,
        headers=headers,
        method="GET"
    )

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


def main():
    key = os.environ.get("BIQUOTE_DEMO_KEY", "").strip()

    if not key:
        raise SystemExit("BIQUOTE_DEMO_KEY secret is missing")

    print("Secret uzunluğu:", len(key))
    print("Başında JSON işareti var mı:", key.startswith("{"))
    print("İçinde accountKey metni var mı:", "accountKey" in key)
    print("İçinde accountId metni var mı:", "accountId" in key)
    print("İçinde Türkçe ı var mı:", "\\u0131" in key)

    try:
        key.encode("latin-1")
    except UnicodeEncodeError as exc:
        bad_char = key[exc.start]
        raise SystemExit(
            f"Non-Latin-1 character at position {exc.start + 1}, "
            f"Unicode U+{ord(bad_char):04X}. Secret hidden."
        ) from None

    history_path = historical_ohlc_path()
    try:
        quote = get_json("/api/XAUUSD")
        ohlc_result = get_json(history_path)
        account_result = get_json("/api/demo/account", key)
        bars = closed_ohlc_bars(ohlc_result)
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

    for field in (
        "bid", "ask", "mid", "timestamp",
        "source", "stale", "marketState"
    ):
        if field in quote:
            print(f"quote.{field}: {quote[field]}")

    print("OHLC interval: 4h")
    print("OHLC request: limit=1000, documented from/to range")
    print("OHLC requested from:", HISTORY_FROM)
    print("OHLC closed bars returned:", len(bars))
    if bars:
        print("OHLC first closed bar:", bars[0]["openTime"])
        print("OHLC latest closed bar:", bars[-1]["openTime"])
        print("OHLC latest closed price:", bars[-1]["close"])

    enough = len(bars) >= BREAKOUT_MIN_CANDLES
    print("Current breakout minimum candles:", BREAKOUT_MIN_CANDLES)
    print("Current breakout history sufficient:", "YES" if enough else "NO")
    if not enough:
        print("Strategy integration remains disabled: insufficient closed OHLC history.")

    account = account_result.get("account", account_result)
    print("Demo account: authenticated read successful.")
    print("No trading commands were sent.")


if __name__ == "__main__":
    main()
