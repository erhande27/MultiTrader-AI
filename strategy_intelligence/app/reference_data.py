"""API-key-free reference rates. These are not tradable OHLCV or execution-cost data."""
from datetime import date
from math import isfinite
import re
import httpx

BASE_URL = "https://api.frankfurter.dev/v2"
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fetch_reference_rate(base: str, quote: str, on_date: str | None = None, client=None) -> dict:
    base = base.upper()
    quote = quote.upper()
    if not CURRENCY_RE.fullmatch(base) or not CURRENCY_RE.fullmatch(quote):
        raise ValueError("base and quote must be three-letter currency/asset codes.")
    if on_date is not None:
        if not isinstance(on_date, str) or not DATE_RE.fullmatch(on_date):
            raise ValueError("date must use YYYY-MM-DD.")
        try:
            date.fromisoformat(on_date)
        except ValueError:
            raise ValueError("date must use YYYY-MM-DD.")
    if base == quote:
        return {
            "base": base, "quote": quote, "date": on_date,
            "rate": 1.0, "provider": "Frankfurter",
            "data_class": "central_bank_reference_rate",
            "backtest_eligible": False, "execution_cost_eligible": False,
        }

    owns_client = client is None
    http = client or httpx.Client(timeout=10.0, follow_redirects=False)
    try:
        params = {"date": on_date} if on_date else {}
        response = http.get(f"{BASE_URL}/rate/{base.lower()}/{quote.lower()}", params=params)
        response.raise_for_status()
        payload = response.json()
    finally:
        if owns_client:
            http.close()

    if not isinstance(payload, dict):
        raise RuntimeError("Provider returned a non-object reference-rate payload.")
    rate = payload.get("rate")
    if (not isinstance(payload.get("base"), str) or payload.get("base").upper() != base
            or not isinstance(payload.get("quote"), str) or payload.get("quote").upper() != quote
            or not isinstance(rate, (int, float)) or isinstance(rate, bool)
            or not isfinite(rate) or rate <= 0
            or not isinstance(payload.get("date"), str)):
        raise RuntimeError("Provider returned an invalid or mismatched reference-rate payload.")

    return {
        "base": base, "quote": quote, "date": payload["date"], "rate": float(rate),
        "provider": "Frankfurter",
        "source_url": f"{BASE_URL}/rate/{base.lower()}/{quote.lower()}",
        "data_class": "central_bank_reference_rate",
        "backtest_eligible": False,
        "execution_cost_eligible": False,
        "limitations": [
            "Reference/mid rates only; not executable bid/ask quotes.",
            "Not OHLCV, intraday history, spread, commission, slippage, or market-impact data.",
            "Must not be used to mark a strategy simulation complete.",
        ],
    }
