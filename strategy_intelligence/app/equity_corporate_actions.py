"""Provider-authorized equity corporate-action normalization and validation."""
from datetime import date
from math import isfinite


def _authorized(value):
    return (
        isinstance(value, dict)
        and value.get("status") == "approved"
        and isinstance(value.get("authorization_reference"), str)
        and bool(value["authorization_reference"].strip())
    )


def _date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _positive(value, allow_zero=False):
    return (
        isinstance(value, (int, float)) and not isinstance(value, bool)
        and isfinite(value) and (value >= 0 if allow_zero else value > 0)
    )


def validate_equity_dividend_context(context):
    if not isinstance(context, dict):
        return False
    provider = context.get("corporate_action_provider")
    quote_currency = context.get("quote_currency")
    if not isinstance(provider, str) or not provider.strip():
        return False
    if not isinstance(quote_currency, str) or len(quote_currency) != 3 or quote_currency.upper() != quote_currency:
        return False
    if not _authorized(context.get("corporate_action_authorization")):
        return False
    events = context.get("dividend_events")
    if not isinstance(events, list) or not events:
        return False
    previous = None
    for event in events:
        if not isinstance(event, dict):
            return False
        event_date = _date(event.get("ex_date"))
        if event_date is None or (previous is not None and event_date < previous):
            return False
        previous = event_date
        if event.get("source") != provider or event.get("currency") != quote_currency:
            return False
        if context.get("symbol") and event.get("symbol") != context.get("symbol"):
            return False
        if not _positive(event.get("amount_per_share")):
            return False
    return True


def validate_equity_corporate_action_context(context):
    if not isinstance(context, dict):
        return False
    provider = context.get("corporate_action_provider")
    events = context.get("corporate_action_events")
    if not isinstance(provider, str) or not provider.strip():
        return False
    if not _authorized(context.get("corporate_action_authorization")):
        return False
    if context.get("corporate_action_coverage_complete") is not True:
        return False
    if context.get("delisted_universe_covered") is not True:
        return False
    if not isinstance(context.get("delisted_universe_reference"), str) or not context["delisted_universe_reference"].strip():
        return False
    if _date(context.get("universe_as_of")) is None:
        return False
    if context.get("adjusted_for_splits") is not True:
        return False
    if context.get("split_adjustment_method") not in ("provider_adjusted", "event_adjusted"):
        return False
    if not isinstance(context.get("split_adjustment_reference"), str) or not context["split_adjustment_reference"].strip():
        return False
    if not isinstance(events, list):
        return False
    symbol = context.get("symbol")
    previous = None
    supported = {"split", "cash_dividend", "stock_dividend", "merger", "spinoff", "symbol_change", "delisting"}
    for event in events:
        if not isinstance(event, dict) or event.get("event_type") not in supported:
            return False
        effective = _date(event.get("effective_date"))
        if effective is None or (previous is not None and effective < previous):
            return False
        previous = effective
        if event.get("source") != provider:
            return False
        if symbol and event.get("symbol") != symbol:
            return False
        kind = event["event_type"]
        if kind == "split" and not _positive(event.get("split_ratio")):
            return False
        if kind == "cash_dividend":
            if not _positive(event.get("amount_per_share"), allow_zero=True):
                return False
            currency = event.get("currency")
            if not isinstance(currency, str) or len(currency) != 3 or currency.upper() != currency:
                return False
        if kind == "stock_dividend" and not _positive(event.get("distribution_ratio")):
            return False
        if kind == "merger":
            if not isinstance(event.get("successor_symbol"), str) or not event["successor_symbol"].strip():
                return False
            if not (_positive(event.get("cash_consideration_per_share"))
                    or _positive(event.get("stock_exchange_ratio"))):
                return False
        if kind == "spinoff":
            if not isinstance(event.get("child_symbol"), str) or not event["child_symbol"].strip():
                return False
            if not _positive(event.get("distribution_ratio")):
                return False
        if kind == "symbol_change":
            if not isinstance(event.get("new_symbol"), str) or not event["new_symbol"].strip():
                return False
        if kind == "delisting":
            outcome = event.get("delisting_outcome")
            if outcome not in ("cash_settlement", "worthless"):
                return False
            amount = event.get("cash_consideration_per_share")
            if not _positive(amount, allow_zero=True):
                return False
            if outcome == "cash_settlement" and amount <= 0:
                return False
            if outcome == "worthless" and amount != 0:
                return False
    if context.get("dividend_policy") == "cashflow" and not validate_equity_dividend_context(context):
        return False
    return True


def normalize_equity_corporate_actions(events, provider, symbol, authorization,
                                       coverage_complete, delisted_universe_covered,
                                       split_adjustment_method, split_adjustment_reference,
                                       quote_currency, dividend_policy="adjusted_total_return",
                                       delisted_universe_reference=None, universe_as_of=None):
    """Normalize dated actions; it does not adjust price bars or invent delisting outcomes."""
    context = {
        "corporate_action_provider": provider,
        "corporate_action_authorization": authorization,
        "corporate_action_coverage_complete": coverage_complete,
        "delisted_universe_covered": delisted_universe_covered,
        "delisted_universe_reference": delisted_universe_reference,
        "universe_as_of": universe_as_of,
        "adjusted_for_splits": True,
        "split_adjustment_method": split_adjustment_method,
        "split_adjustment_reference": split_adjustment_reference,
        "symbol": symbol,
        "quote_currency": quote_currency,
        "dividend_policy": dividend_policy,
        "corporate_action_events": events,
        "dividend_events": [
            {
                "ex_date": event.get("effective_date"),
                "symbol": event.get("symbol"),
                "amount_per_share": event.get("amount_per_share"),
                "currency": event.get("currency"),
                "source": event.get("source"),
            }
            for event in events if isinstance(event, dict) and event.get("event_type") == "cash_dividend"
        ],
    }
    if not validate_equity_corporate_action_context(context):
        raise ValueError("authorized point-in-time corporate actions, split policy and delisted-universe coverage are incomplete or invalid")
    context["backtest_eligible"] = False
    context["eligibility_reason"] = "Corporate actions are normalized but not yet applied to the full historical price/volume and point-in-time universe pipeline."
    return context
