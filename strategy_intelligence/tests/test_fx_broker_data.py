import pytest

from app.fx_broker_data import (
    normalize_oanda_bid_ask_candles,
    normalize_fx_rollover_events,
    validate_fx_rollover_context,
)

AUTH = {"status": "approved", "authorization_reference": "written-provider-permission"}


def oanda_payload():
    return {"candles": [{
        "time": "2026-12-23T10:00:00Z", "complete": True,
        "bid": {"o": "1.0800", "h": "1.0820", "l": "1.0790", "c": "1.0810"},
        "ask": {"o": "1.0802", "h": "1.0822", "l": "1.0792", "c": "1.0812"},
    }]}


def test_oanda_bid_ask_candles_require_permission_evidence():
    with pytest.raises(ValueError, match="authorization"):
        normalize_oanda_bid_ask_candles(oanda_payload(), "EUR_USD", "H1", {})


def test_oanda_bid_ask_candles_preserve_both_sides_and_do_not_claim_execution_ready():
    result = normalize_oanda_bid_ask_candles(oanda_payload(), "EUR_USD", "H1", AUTH)
    assert result["price_components"] == ["B", "A"]
    assert result["bars"][0]["bid"]["c"] == 1.081
    assert result["bars"][0]["ask"]["c"] == 1.0812
    assert result["backtest_eligible"] is False
    assert result["execution_cost_eligible"] is False


def test_oanda_incomplete_or_inverted_candle_is_rejected():
    payload = oanda_payload()
    payload["candles"][0]["complete"] = False
    with pytest.raises(ValueError, match="incomplete"):
        normalize_oanda_bid_ask_candles(payload, "EUR_USD", "H1", AUTH)
    payload = oanda_payload()
    payload["candles"][0]["bid"]["c"] = "1.0815"
    with pytest.raises(ValueError, match="cannot exceed"):
        normalize_oanda_bid_ask_candles(payload, "EUR_USD", "H1", AUTH)


def test_fx_rollover_events_require_provider_authorization_and_chronology():
    events = [{
        "timestamp": "2026-12-23T22:00:00Z", "cash_per_unit_long": -0.0001,
        "cash_per_unit_short": 0.00002, "currency": "USD", "days_charged": 3,
        "source": "TestBroker",
    }]
    context = normalize_fx_rollover_events(events, "TestBroker", "EURUSD", "USD", AUTH)
    assert validate_fx_rollover_context(context) is True
    assert context["rollover_events"][0]["days_charged"] == 3


def test_fx_rollover_events_reject_wrong_currency_or_unsorted_times():
    events = [
        {"timestamp": "2026-12-24T22:00:00Z", "cash_per_unit_long": 0, "cash_per_unit_short": 0,
         "currency": "USD", "days_charged": 1, "source": "TestBroker"},
        {"timestamp": "2026-12-23T22:00:00Z", "cash_per_unit_long": 0, "cash_per_unit_short": 0,
         "currency": "USD", "days_charged": 1, "source": "TestBroker"},
    ]
    with pytest.raises(ValueError, match="incomplete or invalid"):
        normalize_fx_rollover_events(events, "TestBroker", "EURUSD", "USD", AUTH)
