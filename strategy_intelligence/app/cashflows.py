"""Explicit market holding cashflows for research simulations.

All event values are provider-supplied. This module never invents carry, funding,
dividend, or roll rates from OHLC candles.
"""
from datetime import date, datetime
from math import isfinite
from .fx_broker_data import validate_fx_rollover_context
from .crypto_market_data import validate_crypto_funding_context, validate_crypto_market_context
from .equity_corporate_actions import validate_equity_dividend_context

def _parse(value):
    if isinstance(value, datetime):
        return value
    raw = str(value)
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.combine(date.fromisoformat(raw[:10]), datetime.min.time())

def _between(event_time, entry_time, exit_time):
    try:
        stamp = _parse(event_time)
        start = _parse(entry_time)
        end = _parse(exit_time)
        if stamp.tzinfo is None and start.tzinfo is not None:
            stamp = stamp.replace(tzinfo=start.tzinfo)
        if start.tzinfo is None and stamp.tzinfo is not None:
            start = start.replace(tzinfo=stamp.tzinfo)
        if end.tzinfo is None and stamp.tzinfo is not None:
            end = end.replace(tzinfo=stamp.tzinfo)
        return start < stamp <= end
    except (TypeError, ValueError):
        return False

def calculate_market_cashflows(market, side, quantity, multiplier, conversion,
                               entry_time, exit_time, context):
    """Return signed cashflows and transparent warnings for one holding period.

    side is +1 for long and -1 for short. Event cash-per-unit fields are denominated
    in the instrument quote currency and are converted to account currency here.
    """
    result = {"cashflow": 0.0, "events_applied": 0, "warnings": []}
    if quantity is None or multiplier is None or conversion is None:
        result["warnings"].append("contract-aware quantity and currency conversion are required for holding cashflows")
        return result
    if quantity <= 0 or multiplier <= 0 or conversion <= 0:
        result["warnings"].append("invalid quantity, multiplier, or conversion; holding cashflows skipped")
        return result

    def add_unit_event(event, time_key):
        nonlocal result
        if not _between(event.get(time_key), entry_time, exit_time):
            return
        key = "cash_per_unit_long" if side == 1 else "cash_per_unit_short"
        amount = event.get(key)
        if (not isinstance(amount, (int, float)) or isinstance(amount, bool)
                or not isfinite(amount)):
            result["warnings"].append(f"event missing or invalid {key}")
            return
        result["cashflow"] += amount * quantity * multiplier * conversion
        result["events_applied"] += 1

    if market == "crypto":
        if not validate_crypto_market_context(context):
            result["warnings"].append("crypto spot/perpetual/dated-future context is invalid; derivative cashflows skipped")
            return result
        if context.get("market_type") == "perpetual":
            if not validate_crypto_funding_context(context):
                result["warnings"].append("authorized venue funding, mark/index prices and liquidation rules are required; funding cashflows skipped")
                return result
            for event in context.get("funding_rate_series") or []:
                if not _between(event.get("timestamp"), entry_time, exit_time):
                    continue
                rate, mark = event.get("rate"), event.get("mark_price")
                if (not isinstance(rate, (int, float)) or isinstance(rate, bool) or not isfinite(rate)
                        or not isinstance(mark, (int, float)) or isinstance(mark, bool)
                        or not isfinite(mark) or mark <= 0):
                    result["warnings"].append("funding event requires finite numeric rate and positive mark_price")
                    continue
                # Positive funding: longs pay shorts. Negative funding reverses the cashflow.
                result["cashflow"] += -side * mark * quantity * multiplier * conversion * rate
                result["events_applied"] += 1
    elif market == "equities":
        policy = context.get("dividend_policy")
        if policy == "cashflow":
            if not validate_equity_dividend_context(context):
                result["warnings"].append("authorized provider-sourced cash dividend events are required; dividend cashflows skipped")
                return result
            for event in context.get("dividend_events") or []:
                if _between(event.get("ex_date"), entry_time, exit_time):
                    amount = event.get("amount_per_share")
                    if (not isinstance(amount, (int, float)) or isinstance(amount, bool)
                            or not isfinite(amount)):
                        result["warnings"].append("dividend event requires finite numeric amount_per_share")
                        continue
                    result["cashflow"] += side * amount * quantity * multiplier * conversion
                    result["events_applied"] += 1
        elif policy != "adjusted_total_return":
            result["warnings"].append("dividend_policy must be cashflow or adjusted_total_return")
    elif market == "forex":
        rollover_events = context.get("rollover_events") or []
        if rollover_events or context.get("rollover_required") is True:
            if not validate_fx_rollover_context(context):
                result["warnings"].append("broker-authorized dated FX rollover events are required; rollover cashflows skipped")
                return result
            for event in rollover_events:
                add_unit_event(event, "timestamp")
    elif market == "futures":
        if context.get("continuous_contract") is True and context.get("roll_events"):
            result["warnings"].append("futures roll transitions are not cashflows; model the old/new contract fills and roll execution costs separately")
    elif market == "gold":
        for event in context.get("financing_events") or []:
            add_unit_event(event, "timestamp")

    result["cashflow"] = round(result["cashflow"], 8)
    return result
