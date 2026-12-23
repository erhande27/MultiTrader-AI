"""Market-specific data readiness checks for research backtests.

These checks expose missing market conventions; they do not replace a full
instrument-aware execution simulator.
"""
PROFILES = {
    "gold": {
        "label": "Gold",
        "required_context": ["instrument_type", "quote_currency", "tick_size", "contract_multiplier", "quote_to_account_rate", "quantity_step", "minimum_quantity", "quantity_step", "minimum_quantity"],
        "conditional_context": {"instrument_type=futures": ["contract_multiplier", "roll_method"]},
        "known_risks": ["spot XAUUSD and exchange-traded gold futures are not interchangeable",
                        "contract specifications vary by venue"],
    },
    "forex": {
        "label": "Forex",
        "required_context": ["base_currency", "quote_currency", "pip_size", "lot_size", "contract_multiplier", "quote_to_account_rate"],
        "conditional_context": {},
        "known_risks": ["pip value may require account-currency conversion",
                        "spread and rollover costs vary by broker and session"],
    },
    "crypto": {
        "label": "Crypto",
        "required_context": ["venue", "market_type", "quote_currency", "contract_multiplier", "quote_to_account_rate"],
        "conditional_context": {"market_type=perpetual": ["funding_rate_series", "contract_multiplier"]},
        "known_risks": ["perpetual funding and venue-specific liquidation rules can dominate results",
                        "24/7 trading makes session assumptions venue-specific"],
    },
    "equities": {
        "label": "Equities",
        "required_context": ["exchange", "adjusted_for_splits", "dividend_policy", "contract_multiplier", "quote_to_account_rate"],
        "conditional_context": {},
        "known_risks": ["corporate actions and delisted securities affect historical results",
                        "survivorship bias must be controlled"],
    },
    "futures": {
        "label": "Futures",
        "required_context": ["exchange", "contract_multiplier", "tick_size", "roll_method", "quote_to_account_rate"],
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
    condition = profile["conditional_context"].get(
        f"instrument_type={context.get('instrument_type')}",
        profile["conditional_context"].get(f"market_type={context.get('market_type')}", []),
    )
    required.extend(condition)
    numeric_positive = {"tick_size", "contract_multiplier", "pip_size", "lot_size", "quote_to_account_rate", "quantity_step", "minimum_quantity", "quantity_step", "minimum_quantity"}
    missing = []
    for key in required:
        value = context.get(key)
        if key == "adjusted_for_splits":
            if value is not True:
                missing.append(key)
        elif key in numeric_positive:
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
                missing.append(key)
        elif value in (None, ""):
            missing.append(key)
    return {
        "market": market,
        "ready": not missing,
        "missing": missing,
        "known_risks": profile["known_risks"],
        "note": "Readiness checks only; complete market microstructure simulation is not implied.",
    }
