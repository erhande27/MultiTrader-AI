"""BiQuote XAUUSD + demo-account read-only check. Never sends trading commands."""
import json
import os
import sys

# GitHub Actions logs may use a legacy locale; keep Turkish/API text UTF-8 safe.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")

from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://biquote.io"


def get_json(path, demo_key=None):
    # Deliberately GET-only. Do not add POST/PATCH/DELETE calls here.
    if path not in ("/api/XAUUSD", "/api/demo/account"):
        raise ValueError("Endpoint is not on the read-only allowlist")
    headers = {"Accept": "application/json"}
    if demo_key is not None:
        headers["X-Demo-Key"] = demo_key
    request = Request(BASE_URL + path, headers=headers, method="GET")
    with urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError(f"BiQuote returned HTTP {response.status}")
        return json.loads(response.read().decode("utf-8"))
def main():
    key = os.environ.get("BIQUOTE_DEMO_KEY", "").strip()
        print("Secret uzunluğu:", len(key))
    print("Başında JSON işareti var mı:", key.startswith("{"))
    print("İçinde accountKey metni var mı:", "accountKey" in key)
    print("İçinde accountId metni var mı:", "accountId" in key)
    print("İçinde Türkçe ı var mı:", "\u0131" in key)
    if not key:
        raise SystemExit("BIQUOTE_DEMO_KEY secret is missing")
        print("Secret uzunluğu:", len(key))
print("Başında JSON işareti var mı:", key.startswith("{"))
print("İçinde accountKey metni var mı:", "accountKey" in key)
print("İçinde accountId metni var mı:", "accountId" in key)
print("İçinde Türkçe ı var mı:", "\u0131" in key)
    try:
        # HTTP header values must be Latin-1 encodable. Never print the key.
        key.encode("latin-1")
    except UnicodeEncodeError as exc:
        bad_char = key[exc.start]
        raise SystemExit(
            "BIQUOTE_DEMO_KEY has a non-Latin-1 character at character "
            f"{exc.start + 1} (Unicode U+{ord(bad_char):04X}); "
            "the secret value itself is not displayed."
        ) from None

    try:
        quote = get_json("/api/XAUUSD")
        account_result = get_json("/api/demo/account", key)
    except Exception as exc:
        # Never print exception text: it may contain non-ASCII data or request details.
        code = getattr(exc, "code", None)
        if code:
            raise SystemExit(f"BiQuote read-only check failed: HTTP {code}") from None
        raise SystemExit(f"BiQuote read-only check failed: {type(exc).__name__} (details suppressed)") from None

    account = account_result.get("account", account_result)
    print("BIQUOTE READ-ONLY CHECK")
    print("Mode: READ ONLY (GET requests only)")
    print("Instrument: XAUUSD")
    for field in ("bid", "ask", "mid", "timestamp", "source", "stale", "marketState"):
        if field in quote:
            print(f"quote.{field}: {quote[field]}")
    print("Demo account (secret omitted):")
    for field in ("id", "currency", "balance", "equity", "margin", "freeMargin",
                  "marginLevel", "floatingProfit", "leverage", "stopOutLevel",
                  "openPositions", "pendingOrders"):
        if field in account:
            print(f"account.{field}: {account[field]}")
    print("Result: both public XAUUSD quote and authenticated demo-account reads succeeded.")
    print("No order, reset, account update, or delete request was sent.")


if __name__ == "__main__":
    main()
