
"""BiQuote XAUUSD + demo-account read-only check."""
import json
import os
import sys

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")

from urllib.request import Request, urlopen

BASE_URL = "https://biquote.io"


def get_json(path, demo_key=None):
    if path not in ("/api/XAUUSD", "/api/demo/account"):
        raise ValueError("Endpoint not allowed")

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


def main():
    key = os.environ.get("BIQUOTE_DEMO_KEY", "").strip()

    if not key:
        raise SystemExit("BIQUOTE_DEMO_KEY secret is missing")

    print("Secret uzunluğu:", len(key))
    print("Başında JSON işareti var mı:", key.startswith("{"))
    print("İçinde accountKey metni var mı:", "accountKey" in key)
    print("İçinde accountId metni var mı:", "accountId" in key)
    print("İçinde Türkçe ı var mı:", "\u0131" in key)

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
        account_result = get_json("/api/demo/account", key)
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code:
            raise SystemExit(f"BiQuote HTTP error: {code}") from None
        raise SystemExit(
            f"BiQuote read-only check failed: {type(exc).__name__}"
        ) from None

    account = account_result.get("account", account_result)

    print("BIQUOTE READ-ONLY CHECK")
    print("Mode: READ ONLY")
    print("Instrument: XAUUSD")

    for field in (
        "bid", "ask", "mid", "timestamp",
        "source", "stale", "marketState"
    ):
        if field in quote:
            print(f"quote.{field}: {quote[field]}")

    print("Demo account: authenticated read successful.")
    print("No trading commands were sent.")


if __name__ == "__main__":
    main()
    
