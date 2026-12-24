"""Strict separation of crypto spot, perpetual and dated-futures data."""
from datetime import datetime
from math import isfinite


def has_crypto_source_authorization(value):
    return (
        isinstance(value, dict)
        and value.get("status") == "approved"
        and isinstance(value.get("authorization_reference"), str)
        and bool(value["authorization_reference"].strip())
    )


def _stamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def validate_crypto_funding_context(context):
    """Require authorized, chronological mark/index-linked perpetual funding events."""
    if not isinstance(context, dict) or context.get("market_type") != "perpetual":
        return False
    provider = context.get("funding_provider")
    instrument = context.get("instrument")
    events = context.get("funding_rate_series")
    interval = context.get("funding_interval_seconds")
    authorization = context.get("funding_authorization")
    liquidation = context.get("liquidation_rules")
    if not isinstance(provider, str) or not provider.strip():
        return False
    if not isinstance(instrument, str) or not instrument.strip():
        return False
    if not has_crypto_source_authorization(authorization):
        return False
    if not isinstance(interval, int) or isinstance(interval, bool) or interval <= 0:
        return False
    if not isinstance(liquidation, dict):
        return False
    if liquidation.get("margin_mode") not in ("isolated", "cross"):
        return False
    initial = liquidation.get("initial_margin_rate")
    maintenance = liquidation.get("maintenance_margin_rate")
    fee = liquidation.get("liquidation_fee_rate")
    leverage = liquidation.get("max_leverage")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) for v in (initial, maintenance, fee, leverage)):
        return False
    if not (0 < maintenance < initial < 1 and 0 <= fee < 1 and leverage >= 1):
        return False
    if not isinstance(events, list) or not events:
        return False
    previous = None
    for event in events:
        if not isinstance(event, dict):
            return False
        stamp = _stamp(event.get("timestamp"))
        if stamp is None or (previous is not None and stamp <= previous):
            return False
        previous = stamp
        if event.get("source") != provider or event.get("instrument") != instrument:
            return False
        rate, mark, index = event.get("rate"), event.get("mark_price"), event.get("index_price")
        if not isinstance(rate, (int, float)) or isinstance(rate, bool) or not isfinite(rate):
            return False
        if not isinstance(mark, (int, float)) or isinstance(mark, bool) or not isfinite(mark) or mark <= 0:
            return False
        if not isinstance(index, (int, float)) or isinstance(index, bool) or not isfinite(index) or index <= 0:
            return False
    return True


def validate_crypto_market_context(context):
    """Reject derivative fields on spot and require expiry/settlement on dated futures."""
    if not isinstance(context, dict):
        return False
    market_type = context.get("market_type")
    if market_type == "spot":
        derivative_fields = (
            "funding_rate_series", "funding_provider", "funding_authorization",
            "liquidation_rules", "expiry", "settlement_method", "margin_rules",
        )
        return not any(context.get(key) not in (None, [], {}) for key in derivative_fields)
    if market_type == "perpetual":
        return validate_crypto_funding_context(context)
    if market_type == "dated_future":
        if _stamp(context.get("expiry")) is None:
            return False
        if context.get("settlement_method") not in ("cash", "physical"):
            return False
        margin = context.get("margin_rules")
        if not isinstance(margin, dict):
            return False
        initial, maintenance = margin.get("initial_margin_rate"), margin.get("maintenance_margin_rate")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) for v in (initial, maintenance)):
            return False
        if not (0 < maintenance < initial < 1):
            return False
        if context.get("continuous_contract") is True and not context.get("roll_events"):
            return False
        return True
    return False


def normalize_crypto_funding_events(events, venue, instrument, interval_seconds, authorization, liquidation_rules):
    """Build a perpetual context only from authorized venue-supplied funding events."""
    context = {
        "market_type": "perpetual",
        "venue": venue,
        "instrument": instrument,
        "funding_provider": venue,
        "funding_interval_seconds": interval_seconds,
        "funding_authorization": authorization,
        "liquidation_rules": liquidation_rules,
        "funding_rate_series": events,
    }
    if not validate_crypto_funding_context(context):
        raise ValueError("authorized perpetual funding, mark/index prices and liquidation rules are incomplete or invalid")
    return context
