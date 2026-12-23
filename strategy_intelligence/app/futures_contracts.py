"""Futures contract specification and actual roll-transition validation."""
from datetime import date, datetime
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


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None


def _positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and value > 0


def _valid_margin(value):
    if not isinstance(value, dict):
        return False
    initial, maintenance = value.get("initial_margin_rate"), value.get("maintenance_margin_rate")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) for v in (initial, maintenance)):
        return False
    return 0 < maintenance < initial < 1


def validate_futures_contract_context(context):
    if not isinstance(context, dict):
        return False
    required_strings = (
        "exchange", "root_symbol", "contract_symbol", "settlement_method",
        "quote_currency", "contract_spec_provider",
    )
    if not all(isinstance(context.get(key), str) and context[key].strip() for key in required_strings):
        return False
    if context["settlement_method"] not in ("cash", "physical"):
        return False
    if len(context["quote_currency"]) != 3 or context["quote_currency"].upper() != context["quote_currency"]:
        return False
    if not _authorized(context.get("contract_spec_authorization")):
        return False
    if not all(_positive(context.get(key)) for key in ("tick_size", "tick_value", "contract_multiplier")):
        return False
    if not _valid_margin(context.get("margin_rules")):
        return False
    expiry = _date(context.get("contract_expiry"))
    first_notice = _date(context.get("first_notice_date"))
    last_trade = _date(context.get("last_trade_date"))
    if expiry is None or first_notice is None or last_trade is None:
        return False
    if not first_notice <= last_trade <= expiry:
        return False

    method = context.get("roll_method")
    continuous = context.get("continuous_contract") is True
    if continuous:
        if method not in ("calendar", "volume", "open_interest", "manual"):
            return False
        chain = context.get("contract_chain")
        events = context.get("roll_events")
        roll_provider = context.get("roll_provider")
        if not isinstance(chain, list) or len(chain) < 2:
            return False
        if not isinstance(roll_provider, str) or not roll_provider.strip():
            return False
        if not _authorized(context.get("roll_authorization")):
            return False
        if not isinstance(events, list) or not events:
            return False
        symbols, expiries = [], []
        for contract in chain:
            if not isinstance(contract, dict):
                return False
            symbol = contract.get("contract_symbol")
            if not isinstance(symbol, str) or not symbol.strip() or symbol in symbols:
                return False
            if contract.get("exchange") != context["exchange"] or contract.get("root_symbol") != context["root_symbol"]:
                return False
            if contract.get("source") != context["contract_spec_provider"]:
                return False
            c_expiry = _date(contract.get("expiry"))
            c_first = _date(contract.get("first_notice_date"))
            c_last = _date(contract.get("last_trade_date"))
            if c_expiry is None or c_first is None or c_last is None or not c_first <= c_last <= c_expiry:
                return False
            if contract.get("settlement_method") not in ("cash", "physical"):
                return False
            if not all(_positive(contract.get(key)) for key in ("tick_size", "tick_value", "contract_multiplier")):
                return False
            if not _valid_margin(contract.get("margin_rules")):
                return False
            symbols.append(symbol)
            expiries.append(c_expiry)
        if expiries != sorted(expiries) or len(set(expiries)) != len(expiries):
            return False
        previous = None
        for event in events:
            if not isinstance(event, dict):
                return False
            stamp = _timestamp(event.get("timestamp"))
            if stamp is None or (previous is not None and stamp <= previous):
                return False
            previous = stamp
            old, new = event.get("from_contract"), event.get("to_contract")
            if old not in symbols or new not in symbols or symbols.index(old) >= symbols.index(new):
                return False
            if event.get("roll_method") != method or event.get("source") != roll_provider:
                return False
            old_contract_data = next(item for item in chain if item.get("contract_symbol") == old)
            if stamp.date() > _date(old_contract_data.get("last_trade_date")):
                return False
            if not _positive(event.get("old_contract_fill")) or not _positive(event.get("new_contract_fill")):
                return False
            if event.get("currency") != context["quote_currency"]:
                return False
    else:
        if method != "none":
            return False
        if context.get("contract_chain") or context.get("roll_events"):
            return False
    return True


def normalize_futures_contract_context(contract, exchange, provider, authorization,
                                      continuous_contract=False, contract_chain=None,
                                      roll_events=None, roll_provider=None,
                                      roll_authorization=None, roll_method="none"):
    if not isinstance(contract, dict):
        raise ValueError("a complete dated futures contract specification is required")
    context = {
        **contract,
        "exchange": exchange,
        "root_symbol": contract.get("root_symbol"),
        "contract_symbol": contract.get("contract_symbol"),
        "contract_spec_provider": provider,
        "contract_spec_authorization": authorization,
        "continuous_contract": continuous_contract,
        "contract_chain": contract_chain or [],
        "roll_events": roll_events or [],
        "roll_provider": roll_provider,
        "roll_authorization": roll_authorization,
        "roll_method": roll_method,
    }
    if not validate_futures_contract_context(context):
        raise ValueError("authorized futures contract specifications, expiry/notice dates, margin or roll transitions are incomplete or invalid")
    context["backtest_eligible"] = False
    context["eligibility_reason"] = "Contract metadata and roll transitions are validated, but historical bid/ask, actual roll execution costs, margin history and liquidity are not yet integrated into the simulator."
    return context
