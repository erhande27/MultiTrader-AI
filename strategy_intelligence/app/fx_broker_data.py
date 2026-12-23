"""Broker-sourced FX bid/ask and rollover normalization.

This module never fetches or fabricates prices/rates. It validates provider exports
and requires explicit permission evidence before accepting them for research.
"""
from datetime import datetime
from math import isfinite


def has_source_authorization(value):
    return (
        isinstance(value, dict)
        and value.get("status") == "approved"
        and isinstance(value.get("authorization_reference"), str)
        and bool(value["authorization_reference"].strip())
    )


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO-8601 string")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be valid ISO-8601") from exc
    if stamp.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return stamp


def _ohlc(component, side):
    if not isinstance(component, dict):
        raise ValueError(f"{side} OHLC component is missing")
    values = {}
    for key in ("o", "h", "l", "c"):
        value = component.get(key)
        if isinstance(value, bool):
            raise ValueError(f"{side}.{key} must be a finite positive number")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{side}.{key} must be a finite positive number") from exc
        if not isfinite(number) or number <= 0:
            raise ValueError(f"{side}.{key} must be a finite positive number")
        values[key] = number
    if values["h"] < max(values["o"], values["c"], values["l"]):
        raise ValueError(f"{side} high is inconsistent with OHLC values")
    if values["l"] > min(values["o"], values["c"], values["h"]):
        raise ValueError(f"{side} low is inconsistent with OHLC values")
    return values


def normalize_oanda_bid_ask_candles(payload, instrument, granularity, authorization):
    """Normalize OANDA v20 candles requested with price=BA; never enables a backtest."""
    if not has_source_authorization(authorization):
        raise ValueError("explicit OANDA data-use authorization evidence is required")
    if not isinstance(instrument, str) or not instrument.strip():
        raise ValueError("instrument is required")
    if not isinstance(granularity, str) or not granularity.strip():
        raise ValueError("granularity is required")
    if not isinstance(payload, dict) or not isinstance(payload.get("candles"), list):
        raise ValueError("OANDA response must contain a candles list")

    bars, previous = [], None
    for item in payload["candles"]:
        if not isinstance(item, dict) or item.get("complete") is not True:
            raise ValueError("incomplete or malformed OANDA candle")
        stamp = _timestamp(item.get("time"))
        if previous is not None and stamp <= previous:
            raise ValueError("candle timestamps must be strictly increasing")
        previous = stamp
        bid = _ohlc(item.get("bid"), "bid")
        ask = _ohlc(item.get("ask"), "ask")
        for key in ("o", "c"):
            if bid[key] > ask[key]:
                raise ValueError(f"bid {key} cannot exceed ask {key}")
        bars.append({
            "timestamp": stamp.isoformat(),
            "bid": bid,
            "ask": ask,
            "mid_open": (bid["o"] + ask["o"]) / 2,
            "mid_close": (bid["c"] + ask["c"]) / 2,
        })
    if not bars:
        raise ValueError("no completed bid/ask candles were supplied")
    return {
        "provider": "OANDA v20",
        "instrument": instrument.upper(),
        "granularity": granularity,
        "price_components": ["B", "A"],
        "authorization": dict(authorization),
        "bars": bars,
        "backtest_eligible": False,
        "execution_cost_eligible": False,
        "eligibility_reason": (
            "Bid/ask candles alone do not establish commission, slippage, market impact, "
            "historical financing, or permission for third-party redistribution."
        ),
    }


def validate_fx_rollover_context(context):
    """Validate broker-authorized, dated, quote-currency rollover cash events."""
    if not isinstance(context, dict):
        return False
    provider = context.get("rollover_provider")
    instrument = context.get("rollover_instrument")
    quote_currency = context.get("quote_currency")
    authorization = context.get("rollover_authorization")
    events = context.get("rollover_events")
    if not all(isinstance(value, str) and value.strip() for value in (provider, instrument, quote_currency)):
        return False
    if len(quote_currency) != 3 or quote_currency.upper() != quote_currency:
        return False
    if not has_source_authorization(authorization) or not isinstance(events, list) or not events:
        return False
    previous = None
    for event in events:
        if not isinstance(event, dict):
            return False
        try:
            stamp = _timestamp(event.get("timestamp"))
        except ValueError:
            return False
        if previous is not None and stamp <= previous:
            return False
        previous = stamp
        if event.get("source") != provider or event.get("currency") != quote_currency:
            return False
        days = event.get("days_charged")
        if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 7:
            return False
        for key in ("cash_per_unit_long", "cash_per_unit_short"):
            value = event.get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value):
                return False
    return True


def normalize_fx_rollover_events(events, provider, instrument, quote_currency, authorization):
    """Validate actual per-unit cash amounts; multi-day amounts must already include days_charged."""
    context = {
        "rollover_required": True,
        "rollover_provider": provider,
        "rollover_instrument": instrument,
        "quote_currency": quote_currency,
        "rollover_authorization": authorization,
        "rollover_events": events,
    }
    if not validate_fx_rollover_context(context):
        raise ValueError("broker-authorized, chronological rollover events are incomplete or invalid")
    return context
