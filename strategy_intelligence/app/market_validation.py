"""Market-specific data readiness checks for research backtests.

A ready context supplies the contract multiplier, quote-to-account conversion,
and venue quantity increments required by the contract-aware sizing model.
"""
import math
PROFILES = {
    "gold": {
        "label": "Gold",
        "required_context": ["instrument_type", "quote_currency", "account_currency", "tick_size", "contract_multiplier",
                             "quote_to_account_rate", "quantity_step", "minimum_quantity"],
        "conditional_context": {"instrument_type=futures": ["roll_method"]},
        "known_risks": ["spot XAUUSD and exchange-traded gold futures are not interchangeable",
                        "contract specifications vary by venue"],
    },
    "forex": {
        "label": "Forex",
        "required_context": ["base_currency", "quote_currency", "account_currency", "pip_size", "lot_size",
                             "contract_multiplier", "quote_to_account_rate", "quantity_step", "minimum_quantity"],
        "conditional_context": {},
        "known_risks": ["pip value may require account-currency conversion",
                        "spread and rollover costs vary by broker and session"],
    },
    "crypto": {
        "label": "Crypto",
        "required_context": ["venue", "market_type", "quote_currency", "account_currency", "contract_multiplier",
                             "quote_to_account_rate", "quantity_step", "minimum_quantity"],
        "conditional_context": {"market_type=perpetual": ["funding_rate_series"]},
        "known_risks": ["perpetual funding and venue-specific liquidation rules can dominate results",
                        "24/7 trading makes session assumptions venue-specific"],
    },
    "equities": {
        "label": "Equities",
        "required_context": ["exchange", "account_currency", "adjusted_for_splits", "dividend_policy", "contract_multiplier",
                             "quote_to_account_rate", "quantity_step", "minimum_quantity"],
        "conditional_context": {},
        "known_risks": ["corporate actions and delisted securities affect historical results",
                        "survivorship bias must be controlled"],
    },
    "futures": {
        "label": "Futures",
        "required_context": ["exchange", "account_currency", "contract_multiplier", "tick_size", "roll_method",
                             "quote_to_account_rate", "quantity_step", "minimum_quantity"],
        "conditional_context": {},
        "known_risks": ["continuous-contract roll adjustments can distort signals",
                        "margin and expiry mechanics are not represented by raw OHLCV"],
    },
}

def validation_profiles():
    return PROFILES

def assess_market_context(market: str, context: dict | None = None) -> dict:
    if market not in PROFILES:
        return {"market": market, "ready": False, "missing": ["supported_market_profile"]}
    context = context or {}
    profile = PROFILES[market]
    required = list(profile["required_context"])
    required.append("execution_costs")
    condition = profile["conditional_context"].get(
        f"instrument_type={context.get('instrument_type')}",
        profile["conditional_context"].get(f"market_type={context.get('market_type')}", []),
    )
    required.extend(condition)
    if market == "equities" and context.get("dividend_policy") == "cashflow":
        required.append("dividend_events")
    if market == "forex" and context.get("rollover_required") is True:
        required.append("rollover_events")
    if market == "futures" and context.get("continuous_contract") is True:
        required.append("roll_events")
    if market == "gold" and context.get("financing_required") is True:
        required.append("financing_events")
    missing = []
    execution = context.get("execution_costs")
    if isinstance(execution, dict):
        for field in ("spread_bps", "commission_bps", "slippage_bps", "market_impact_bps"):
            value = execution.get(field)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
                missing.append(f"execution_costs.{field}")
        if not str(execution.get("source", "")).strip():
            missing.append("execution_costs.source")
        if not str(execution.get("as_of", "")).strip():
            missing.append("execution_costs.as_of")
    else:
        missing.append("execution_costs")
    numeric_positive = {
        "tick_size", "contract_multiplier", "pip_size", "lot_size",
        "quote_to_account_rate", "quantity_step", "minimum_quantity",
    }
    for key in required:
        value = context.get(key)
        if key == "adjusted_for_splits":
            if value is not True:
                missing.append(key)
        elif key in numeric_positive:
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
                missing.append(key)
        elif key.endswith("_events") or key.endswith("_series"):
            if not isinstance(value, list) or not value:
                missing.append(key)
        elif value in (None, ""):
            missing.append(key)
    return {
        "market": market,
        "ready": not missing,
        "simulation_complete": False,
        "simulation_gaps": [
            "provider-sourced spread, commission, slippage and market-impact estimates; impact is not inferred from OHLCV",
            "margin, liquidation, and financing/rollover cashflows where applicable",
            "full corporate actions, futures expiry/roll mechanics, or crypto funding where applicable",
            "partial fills, queue position, order-book depth, and volume participation limits",
            "venue margin, maintenance margin, liquidation fees, borrow availability and forced deleveraging",
        ],
        "missing": missing,
        "known_risks": profile["known_risks"],
        "note": "Context completeness is not simulation completeness. All market families remain manual-review until venue-specific cost and lifecycle models are independently validated.",
    }
