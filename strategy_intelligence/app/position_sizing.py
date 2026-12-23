"""Contract-aware position sizing for research backtests."""
from math import isfinite

def build_sizing(equity: float, risk_fraction: float, stop_distance: float, market_context: dict):
    risk_cash = equity * risk_fraction
    multiplier = market_context.get("contract_multiplier")
    conversion = market_context.get("quote_to_account_rate")
    ready = (
        isinstance(multiplier, (int, float)) and not isinstance(multiplier, bool)
        and isinstance(conversion, (int, float)) and not isinstance(conversion, bool)
        and isfinite(multiplier) and isfinite(conversion)
        and multiplier > 0 and conversion > 0 and stop_distance > 0
    )
    if not ready:
        return {
            "risk_cash": risk_cash,
            "stop_distance": stop_distance,
            "quantity": None,
            "contract_multiplier": None,
            "quote_to_account_rate": None,
            "sizing_mode": "normalized_risk_unit",
        }
    quantity = risk_cash / (stop_distance * multiplier * conversion)
    return {
        "risk_cash": risk_cash,
        "stop_distance": stop_distance,
        "quantity": quantity,
        "contract_multiplier": float(multiplier),
        "quote_to_account_rate": float(conversion),
        "sizing_mode": "contract_aware",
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
