"""Venue-supplied execution cost model for research simulations.

Cost inputs are explicit per-instrument assumptions supplied by a data provider.
No spread, commission, slippage, or impact values are inferred from OHLCV.
"""
from math import isfinite
from .position_sizing import calculate_trade_pnl

_REQUIRED = ("spread_bps", "commission_bps", "slippage_bps", "market_impact_bps")

def validate_execution_costs(config):
    if not isinstance(config, dict):
        return False
    for key in _REQUIRED:
        value = config.get(key)
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not isfinite(value) or value < 0):
            return False
    return bool(str(config.get("source", "")).strip()) and bool(str(config.get("as_of", "")).strip())

def calculate_execution_pnl(entry, exit_price, side, sizing, fee_bps, slippage_bps, market_context):
    """Return net PnL and an auditable two-sided cost breakdown."""
    config = (market_context or {}).get("execution_costs")
    if not validate_execution_costs(config):
        gross_before_legacy_costs = calculate_trade_pnl(entry, exit_price, side, sizing, 0, 0)
        pnl = calculate_trade_pnl(entry, exit_price, side, sizing, fee_bps, slippage_bps)
        return pnl, {
            "model": "legacy_bps_fallback",
            "cost": round(gross_before_legacy_costs - pnl, 8),
            "warning": "Provider-sourced spread, commission, slippage, impact and provenance are incomplete.",
        }

    per_fill_rate = (
        config["spread_bps"] / 2
        + config["commission_bps"]
        + config["slippage_bps"]
        + config["market_impact_bps"]
    ) / 10000
    quantity = sizing.get("quantity")
    if quantity is not None:
        notional = (entry + exit_price) * quantity * sizing["contract_multiplier"] * sizing["quote_to_account_rate"]
        gross = (exit_price - entry) * side * quantity * sizing["contract_multiplier"] * sizing["quote_to_account_rate"]
        cost = notional * per_fill_rate
        pnl = gross - cost
    else:
        # Normalized research unit: preserve the stop-risk normalization, with
        # the same two-fill notional cost ratio. This cannot be promoted.
        gross = calculate_trade_pnl(entry, exit_price, side, sizing, 0, 0)
        stop_fraction = sizing["stop_distance"] / entry
        cost = sizing["risk_cash"] * ((entry + exit_price) / entry) * per_fill_rate / stop_fraction
        pnl = gross - cost
    return pnl, {
        "model": "provider_supplied_two_sided",
        "cost": round(cost, 8),
        "spread_bps": config["spread_bps"],
        "commission_bps": config["commission_bps"],
        "slippage_bps": config["slippage_bps"],
        "market_impact_bps": config["market_impact_bps"],
        "source": config["source"],
        "as_of": config["as_of"],
    }
