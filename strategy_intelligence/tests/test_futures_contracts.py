import pytest

from app.futures_contracts import normalize_futures_contract_context, validate_futures_contract_context

AUTH = {"status": "approved", "authorization_reference": "written-exchange-permission"}


def single_contract():
    return {
        "root_symbol": "ES", "contract_symbol": "ESH27",
        "contract_expiry": "2027-03-19", "first_notice_date": "2027-03-01",
        "last_trade_date": "2027-03-19", "settlement_method": "cash",
        "quote_currency": "USD", "tick_size": 0.25, "tick_value": 12.5,
        "contract_multiplier": 50,
        "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.08},
    }


def test_single_dated_contract_requires_authorized_contract_spec_and_dates():
    context = normalize_futures_contract_context(single_contract(), "CME", "CME",
        AUTH, roll_method="none")
    assert validate_futures_contract_context(context) is True
    assert context["backtest_eligible"] is False
    context["first_notice_date"] = "2027-03-20"
    assert validate_futures_contract_context(context) is False


def test_continuous_contract_requires_sorted_chain_and_actual_roll_fills():
    chain = [
        {"root_symbol": "ES", "contract_symbol": "ESH27", "expiry": "2027-03-19",
         "first_notice_date": "2027-03-01", "last_trade_date": "2027-03-19",
         "settlement_method": "cash", "tick_size": 0.25, "tick_value": 12.5,
         "contract_multiplier": 50, "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.08},
         "exchange": "CME", "source": "CME"},
        {"root_symbol": "ES", "contract_symbol": "ESM27", "expiry": "2027-06-18",
         "first_notice_date": "2027-06-01", "last_trade_date": "2027-06-18",
         "settlement_method": "cash", "tick_size": 0.25, "tick_value": 12.5,
         "contract_multiplier": 50, "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.08},
         "exchange": "CME", "source": "CME"},
    ]
    roll_events = [{
        "timestamp": "2027-03-10T15:00:00Z", "from_contract": "ESH27",
        "to_contract": "ESM27", "old_contract_fill": 5200.0,
        "new_contract_fill": 5210.0, "roll_method": "calendar",
        "currency": "USD", "source": "TestBroker",
    }]
    context = normalize_futures_contract_context(
        single_contract(), "CME", "CME", AUTH, True, chain, roll_events,
        "TestBroker", AUTH, "calendar",
    )
    assert validate_futures_contract_context(context) is True
    context["roll_events"][0]["new_contract_fill"] = 0
    assert validate_futures_contract_context(context) is False


def test_roll_transition_rejects_wrong_contract_order_or_unauthorized_source():
    chain = [
        {"root_symbol": "ES", "contract_symbol": "ESH27", "expiry": "2027-03-19",
         "first_notice_date": "2027-03-01", "last_trade_date": "2027-03-19",
         "settlement_method": "cash", "tick_size": 0.25, "tick_value": 12.5,
         "contract_multiplier": 50, "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.08},
         "exchange": "CME", "source": "CME"},
        {"root_symbol": "ES", "contract_symbol": "ESM27", "expiry": "2027-06-18",
         "first_notice_date": "2027-06-01", "last_trade_date": "2027-06-18",
         "settlement_method": "cash", "tick_size": 0.25, "tick_value": 12.5,
         "contract_multiplier": 50, "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.08},
         "exchange": "CME", "source": "CME"},
    ]
    events = [{
        "timestamp": "2027-03-10T15:00:00Z", "from_contract": "ESM27",
        "to_contract": "ESH27", "old_contract_fill": 5210.0,
        "new_contract_fill": 5200.0, "roll_method": "calendar",
        "currency": "USD", "source": "TestBroker",
    }]
    with pytest.raises(ValueError, match="authorized futures contract"):
        normalize_futures_contract_context(
            single_contract(), "CME", "CME", AUTH, True, chain, events,
            "TestBroker", {}, "calendar",
        )
