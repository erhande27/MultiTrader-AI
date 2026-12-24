"""Contract-aware position sizing for research backtests."""
from math import floor, isfinite

def build_sizing(equity: float, risk_fraction: float, stop_distance: float, market_context: dict):
    risk_cash = equity * risk_fraction
    multiplier = market_context.get("contract_multiplier")
    conversion = market_context.get("quote_to_account_rate")
    step = market_context.get("quantity_step")
    minimum = market_context.get("minimum_quantity")
    ready = all(
        isinstance(value, (int, float)) and not isinstance(value, bool)
        and isfinite(value) and value > 0
        for value in (multiplier, conversion, step, minimum)
    ) and stop_distance > 0
    if not ready:
        return {
            "risk_cash": risk_cash,
            "stop_distance": stop_distance,
            "quantity": None,
            "contract_multiplier": None,
            "quote_to_account_rate": None,
            "sizing_mode": "normalized_risk_unit",
            "comparison_ready": False,
            "can_trade": True,
        }
    raw_quantity = risk_cash / (stop_distance * multiplier * conversion)
    quantity = floor((raw_quantity / step) + 1e-12) * step
    if quantity + 1e-12 < minimum:
        return {
            "risk_cash": risk_cash,
            "stop_distance": stop_distance,
            "quantity": None,
            "contract_multiplier": float(multiplier),
            "quote_to_account_rate": float(conversion),
            "sizing_mode": "below_minimum_quantity",
            "comparison_ready": False,
            "can_trade": False,
        }
    return {
        "risk_cash": risk_cash,
        "stop_distance": stop_distance,
        "quantity": quantity,
        "contract_multiplier": float(multiplier),
        "quote_to_account_rate": float(conversion),
        "sizing_mode": "contract_aware",
        "comparison_ready": True,
        "can_trade": True,
    }

def calculate_trade_pnl(entry: float, exit_price: float, side: int, sizing: dict,
                        fee_bps: float, slippage_bps: float) -> float:
    cost_rate = (fee_bps + slippage_bps) / 10000
    quantity = sizing.get("quantity")
    if quantity is None:
        risk_cash = sizing["risk_cash"]
        stop_distance = sizing["stop_distance"]
        pnl_pct = ((exit_price - entry) / entry) * side - 2 * cost_rate
        return risk_cash * (pnl_pct / (stop_distance / entry))
    multiplier = sizing["contract_multiplier"]
    conversion = sizing["quote_to_account_rate"]
    gross = (exit_price - entry) * side * quantity * multiplier * conversion
    costs = (entry + exit_price) * quantity * multiplier * conversion * cost_rate
    return gross - costs
