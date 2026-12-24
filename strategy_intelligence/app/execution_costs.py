"""Venue-sourced execution costs for research simulations.

Supports either a static, provenance-backed snapshot or timestamped historical
observations. No costs are inferred from OHLCV. Values are charged on each fill.
"""
from datetime import datetime, timezone
from math import isfinite
from .position_sizing import calculate_trade_pnl

_FIELDS = ("spread_bps", "commission_bps", "slippage_bps", "market_impact_bps")


def _stamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _valid_cost_values(item):
    return isinstance(item, dict) and all(
        isinstance(item.get(key), (int, float)) and not isinstance(item.get(key), bool)
        and isfinite(item[key]) and item[key] >= 0 for key in _FIELDS
    )


def _authorized(value):
    return (
        isinstance(value, dict)
        and value.get("status") == "approved"
        and isinstance(value.get("authorization_reference"), str)
        and bool(value["authorization_reference"].strip())
    )


def validate_execution_costs(config):
    if not isinstance(config, dict):
        return False
    if config.get("cost_basis") != "per_fill_bps":
        return False
    if not str(config.get("source", "")).strip() or not str(config.get("as_of", "")).strip():
        return False
    as_of = _stamp(config.get("as_of"))
    if as_of is None:
        return False
    max_age = config.get("max_age_seconds")
    if (not isinstance(max_age, (int, float)) or isinstance(max_age, bool)
            or not isfinite(max_age) or max_age <= 0):
        return False
    observations = config.get("observations")
    if observations is not None:
        if not isinstance(observations, list) or not observations:
            return False
        stamps = []
        as_of = _stamp(config.get("as_of"))
        for observation in observations:
            stamp = _stamp(observation.get("timestamp")) if isinstance(observation, dict) else None
            if stamp is None or not _valid_cost_values(observation):
                return False
            stamps.append(stamp)
        if any(b <= a for a, b in zip(stamps, stamps[1:])):
            return False
        if stamps[-1] > as_of:
            return False
        return True
    return _valid_cost_values(config)


def _cost_observation(config, fill_time, require_time=False):
    observations = config.get("observations")
    if observations is None:
        if not require_time and fill_time is None:
            return config
        stamp = _stamp(fill_time)
        as_of = _stamp(config.get("as_of"))
        if stamp is None or as_of is None:
            return None
        age = (stamp - as_of).total_seconds()
        if age < 0 or age > config.get("max_age_seconds", 0):
            return None
        return config
    stamp = _stamp(fill_time)
    if stamp is None:
        return None
    eligible = [item for item in observations if _stamp(item["timestamp"]) <= stamp]
    if not eligible:
        return None
    selected = eligible[-1]
    age = (stamp - _stamp(selected["timestamp"])).total_seconds()
    if age > config.get("max_age_seconds", 86400):
        return None
    return selected


def _fallback(entry, exit_price, side, sizing, fee_bps, slippage_bps, warning):
    gross = calculate_trade_pnl(entry, exit_price, side, sizing, 0, 0)
    pnl = calculate_trade_pnl(entry, exit_price, side, sizing, fee_bps, slippage_bps)
    return pnl, {
        "model": "legacy_bps_fallback",
        "cost": round(gross - pnl, 8),
        "warning": warning,
    }


def calculate_execution_pnl(entry, exit_price, side, sizing, fee_bps, slippage_bps,
                            market_context, entry_time=None, exit_time=None, market=None):
    """Return net PnL and an auditable entry/exit cost breakdown."""
    config = (market_context or {}).get("execution_costs")
    if market is not None and (not isinstance(config, dict) or not _authorized(config.get("authorization"))):
        return _fallback(entry, exit_price, side, sizing, fee_bps, slippage_bps,
                         "Explicit provider authorization evidence is missing for market-specific costs.")
    if not validate_execution_costs(config):
        return _fallback(entry, exit_price, side, sizing, fee_bps, slippage_bps,
                         "Provider-sourced execution costs or provenance are incomplete.")
    entry_costs = _cost_observation(config, entry_time, require_time=market is not None)
    exit_costs = _cost_observation(config, exit_time, require_time=market is not None)
    if entry_costs is None or exit_costs is None:
        return _fallback(entry, exit_price, side, sizing, fee_bps, slippage_bps,
                         "No sufficiently recent provider cost observation covers entry and exit timestamps.")

    quantity = sizing.get("quantity")
    if quantity is not None:
        multiplier = sizing["contract_multiplier"]
        conversion = sizing["quote_to_account_rate"]
        gross = (exit_price - entry) * side * quantity * multiplier * conversion
        entry_notional = entry * quantity * multiplier * conversion
        exit_notional = exit_price * quantity * multiplier * conversion
    else:
        gross = calculate_trade_pnl(entry, exit_price, side, sizing, 0, 0)
        entry_notional = sizing["risk_cash"] / (sizing["stop_distance"] / entry)
        exit_notional = entry_notional * exit_price / entry

    def fill_cost(notional, item):
        # Spread is a full quoted spread, so half is charged at each fill.
        bps = item["spread_bps"] / 2 + item["commission_bps"] + item["slippage_bps"] + item["market_impact_bps"]
        return notional * bps / 10000

    entry_cost = fill_cost(entry_notional, entry_costs)
    exit_cost = fill_cost(exit_notional, exit_costs)
    cost = entry_cost + exit_cost
    pnl = gross - cost
    return pnl, {
        "model": "provider_supplied_historical_two_sided" if config.get("observations") else "provider_supplied_static_two_sided",
        "cost": round(cost, 8),
        "entry_cost": round(entry_cost, 8),
        "exit_cost": round(exit_cost, 8),
        "entry_observation": entry_costs.get("timestamp", config.get("as_of")),
        "exit_observation": exit_costs.get("timestamp", config.get("as_of")),
        "source": config["source"],
        "as_of": config["as_of"],
    }
