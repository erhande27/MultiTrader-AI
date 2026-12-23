"""Market-specific data readiness checks for research backtests.

A ready context supplies the contract multiplier, quote-to-account conversion,
and venue quantity increments required by the contract-aware sizing model.
"""
import math
from .execution_costs import validate_execution_costs
from .fx_broker_data import has_source_authorization, validate_fx_rollover_context
from .crypto_market_data import validate_crypto_market_context
from .equity_corporate_actions import validate_equity_corporate_action_context
from .futures_contracts import validate_futures_contract_context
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
        "conditional_context": {
            "market_type=perpetual": ["funding_rate_series", "funding_provider", "funding_authorization", "funding_interval_seconds", "liquidation_rules"],
            "market_type=dated_future": ["expiry", "settlement_method", "margin_rules"],
        },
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

SIMULATION_REQUIREMENTS = {
    "gold": [
        "historical broker bid/ask quotes with session timestamps and spread",
        "instrument-specific commission, slippage and size-dependent market-impact evidence",
        "XAUUSD swap/financing or exact gold-futures expiry, settlement and roll fills",
        "tick size/value, contract multiplier, margin and forced-liquidation rules",
        "liquidity/volume participation and tick-level stop-gap validation",
    ],
    "forex": [
        "broker-specific historical bid/ask spreads by pair, session and volatility regime",
        "per-lot commission, slippage and liquidity/volume participation evidence",
        "dated long/short rollover and triple-swap calendar",
        "account-currency pip conversion, leverage, margin-call and stop-out rules",
        "short-term quote/tick history to validate stop execution and gaps",
    ],
    "crypto": [
        "venue-specific spot/perpetual contract metadata and historical fee tiers",
        "timestamped funding, mark/index prices, and historical bid/ask/order-book depth",
        "volume participation, partial-fill and latency evidence",
        "initial/maintenance margin, liquidation fee, bankruptcy price and insurance-fund rules",
        "delisting, contract migration and venue outage history",
    ],
    "equities": [
        "point-in-time constituent universe including delisted securities",
        "complete split, dividend, merger, spin-off and symbol-change history",
        "exchange fees, historical bid/ask spreads, auctions, halts and liquidity participation",
        "short availability, borrow rates, locate fees and recall/buy-in rules",
        "currency conversion and broker margin/financing rules",
    ],
    "futures": [
        "individual listed-contract history, not only back-adjusted continuous prices",
        "expiry calendar, settlement methodology, first-notice/last-trade dates and actual roll fills",
        "exchange/broker commissions, bid/ask spread, tick value and slippage",
        "historical initial/maintenance margin, intraday margin changes and liquidation rules",
        "price limits, halts, volume participation and contract-specific liquidity",
    ],
}

def validation_profiles():
    return {
        market: {**profile, "simulation_requirements": SIMULATION_REQUIREMENTS[market]}
        for market, profile in PROFILES.items()
    }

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
    if not validate_execution_costs(execution):
        missing.append("execution_costs (valid provider provenance and static values or chronological historical observations)")
    if market == "forex" and not has_source_authorization((execution or {}).get("authorization")):
        missing.append("execution_costs (explicit broker authorization evidence required)")
    if market == "crypto" and not validate_crypto_market_context(context):
        missing.append("crypto_market_type_specific_data (spot/perpetual/dated-future fields and permissions must not be mixed)")
    if market == "equities" and context.get("adjusted_for_splits") is True and not validate_equity_corporate_action_context(context):
        missing.append("corporate_action_provenance (provider authorization, split adjustment method, complete event coverage and delisted universe required)")
    if market == "futures" and not validate_futures_contract_context(context):
        missing.append("futures_contract_lifecycle (authorized contract specification, expiry/notice dates, margin rules and actual roll transitions required)")
    numeric_positive = {
        "tick_size", "tick_value", "contract_multiplier", "pip_size", "lot_size",
        "quote_to_account_rate", "quantity_step", "minimum_quantity", "funding_interval_seconds",
    }
    for key in required:
        value = context.get(key)
        if key == "adjusted_for_splits":
            if value is not True:
                missing.append(key)
        elif key in numeric_positive:
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
                missing.append(key)
        elif key == "rollover_events" and market == "forex":
            if not validate_fx_rollover_context(context):
                missing.append("rollover_events (broker authorization, dated long/short cash amounts and quote currency required)")
        elif key.endswith("_events") or key.endswith("_series"):
            if not isinstance(value, list) or not value:
                missing.append(key)
        elif value in (None, ""):
            missing.append(key)
    return {
        "market": market,
        "ready": not missing,
        "simulation_complete": False,
        "simulation_gaps": SIMULATION_REQUIREMENTS[market],
        "missing": missing,
        "known_risks": profile["known_risks"],
        "note": "Context completeness is not simulation completeness. All market families remain manual-review until venue-specific cost and lifecycle models are independently validated.",
    }
