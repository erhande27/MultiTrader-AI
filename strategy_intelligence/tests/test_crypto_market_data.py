import pytest

from app.crypto_market_data import normalize_crypto_funding_events, validate_crypto_funding_context, validate_crypto_market_context


AUTH = {"status": "approved", "authorization_reference": "written-venue-permission"}


def perpetual_context():
    return {
        "market_type": "perpetual", "venue": "ExampleVenue", "instrument": "BTCUSDT",
        "funding_provider": "ExampleVenue", "funding_interval_seconds": 28800,
        "funding_authorization": AUTH,
        "liquidation_rules": {
            "margin_mode": "isolated", "initial_margin_rate": 0.1,
            "maintenance_margin_rate": 0.005, "liquidation_fee_rate": 0.005,
            "max_leverage": 10,
        },
        "funding_rate_series": [{
            "timestamp": "2026-12-23T08:00:00Z", "rate": 0.0001,
            "mark_price": 90000.0, "index_price": 89990.0,
            "source": "ExampleVenue", "instrument": "BTCUSDT",
        }],
    }


def test_spot_context_is_separate_from_derivatives():
    assert validate_crypto_market_context({"market_type": "spot"}) is True
    context = {"market_type": "spot", "funding_rate_series": [{"rate": 0.001}]}
    assert validate_crypto_market_context(context) is False


def test_perpetual_requires_authorized_mark_index_funding_and_liquidation_rules():
    context = perpetual_context()
    assert validate_crypto_funding_context(context) is True
    assert validate_crypto_market_context(context) is True
    context["funding_authorization"] = {}
    assert validate_crypto_market_context(context) is False


def test_perpetual_funding_rejects_bad_order_and_missing_index_price():
    context = perpetual_context()
    context["funding_rate_series"].append(dict(context["funding_rate_series"][0]))
    assert validate_crypto_market_context(context) is False
    context = perpetual_context()
    del context["funding_rate_series"][0]["index_price"]
    assert validate_crypto_market_context(context) is False


def test_dated_future_requires_expiry_settlement_and_margin_rules():
    context = {
        "market_type": "dated_future", "expiry": "2027-03-26T08:00:00Z",
        "settlement_method": "cash",
        "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.05},
    }
    assert validate_crypto_market_context(context) is True
    context.pop("expiry")
    assert validate_crypto_market_context(context) is False


def test_unknown_crypto_market_type_is_rejected():
    assert validate_crypto_market_context({"market_type": "futures"}) is False



def test_normalize_crypto_funding_events_requires_authorized_provider_records():
    context = perpetual_context()
    normalized = normalize_crypto_funding_events(
        context["funding_rate_series"], context["venue"], context["instrument"],
        context["funding_interval_seconds"], context["funding_authorization"],
        context["liquidation_rules"],
    )
    assert validate_crypto_market_context(normalized) is True
    with pytest.raises(ValueError, match="authorized perpetual funding"):
        normalize_crypto_funding_events(
            context["funding_rate_series"], context["venue"], context["instrument"],
            context["funding_interval_seconds"], {}, context["liquidation_rules"],
        )
