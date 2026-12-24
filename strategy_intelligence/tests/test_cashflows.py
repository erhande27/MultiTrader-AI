from app.cashflows import calculate_market_cashflows

def test_crypto_positive_funding_is_paid_by_longs_and_received_by_shorts():
    context = {
        "market_type": "perpetual", "instrument": "BTCUSDT",
        "funding_provider": "TestVenue", "funding_interval_seconds": 28800,
        "funding_authorization": {"status": "approved", "authorization_reference": "written-venue-permission"},
        "liquidation_rules": {"margin_mode": "isolated", "initial_margin_rate": 0.1,
                              "maintenance_margin_rate": 0.005, "liquidation_fee_rate": 0.005,
                              "max_leverage": 10},
        "funding_rate_series": [
            {"timestamp": "2026-01-02T00:00:00+00:00", "rate": 0.001, "mark_price": 100,
             "index_price": 100, "source": "TestVenue", "instrument": "BTCUSDT"}
        ],
    }
    long = calculate_market_cashflows("crypto", 1, 2, 1, 1, "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    short = calculate_market_cashflows("crypto", -1, 2, 1, 1, "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    assert long["cashflow"] == -0.2
    assert short["cashflow"] == 0.2

def test_equity_cash_dividend_is_received_by_long_and_owed_by_short():
    context = {
        "dividend_policy": "cashflow", "quote_currency": "USD",
        "corporate_action_provider": "TestData",
        "corporate_action_authorization": {"status": "approved", "authorization_reference": "written-permission"},
        "dividend_events": [{"ex_date": "2026-01-02", "amount_per_share": 0.5,
                             "currency": "USD", "source": "TestData"}],
    }
    long = calculate_market_cashflows("equities", 1, 10, 1, 1, "2026-01-01", "2026-01-03", context)
    short = calculate_market_cashflows("equities", -1, 10, 1, 1, "2026-01-01", "2026-01-03", context)
    assert long["cashflow"] == 5
    assert short["cashflow"] == -5

def test_fx_rollover_event_uses_side_specific_cash_per_unit():
    context = {
        "rollover_required": True, "rollover_provider": "TestBroker",
        "rollover_instrument": "EURUSD", "quote_currency": "USD",
        "rollover_authorization": {"status": "approved", "authorization_reference": "written-permission"},
        "rollover_events": [{
            "timestamp": "2026-01-02T00:00:00+00:00",
            "cash_per_unit_long": -0.1, "cash_per_unit_short": 0.04,
            "currency": "USD", "days_charged": 1, "source": "TestBroker",
        }],
    }
    long = calculate_market_cashflows("forex", 1, 100, 1, 1, "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    short = calculate_market_cashflows("forex", -1, 100, 1, 1, "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    assert long["cashflow"] == -10
    assert short["cashflow"] == 4

def test_cashflows_exclude_events_outside_holding_period():
    context = {
        "market_type": "perpetual", "instrument": "BTCUSDT",
        "funding_provider": "TestVenue", "funding_interval_seconds": 28800,
        "funding_authorization": {"status": "approved", "authorization_reference": "written-venue-permission"},
        "liquidation_rules": {"margin_mode": "isolated", "initial_margin_rate": 0.1,
                              "maintenance_margin_rate": 0.005, "liquidation_fee_rate": 0.005,
                              "max_leverage": 10},
        "funding_rate_series": [
            {"timestamp": "2026-01-01T00:00:00+00:00", "rate": 0.01, "mark_price": 100,
             "index_price": 100, "source": "TestVenue", "instrument": "BTCUSDT"},
            {"timestamp": "2026-01-04T00:00:00+00:00", "rate": 0.01, "mark_price": 100,
             "index_price": 100, "source": "TestVenue", "instrument": "BTCUSDT"},
        ],
    }
    result = calculate_market_cashflows("crypto", 1, 1, 1, 1, "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    assert result["events_applied"] == 0
    assert result["cashflow"] == 0

def test_cashflow_calculation_refuses_to_invent_missing_contract_quantity():
    result = calculate_market_cashflows("crypto", 1, None, None, None, "2026-01-01", "2026-01-03", {})
    assert result["cashflow"] == 0
    assert result["warnings"]


def test_non_finite_funding_rate_is_skipped_with_warning():
    context = {
        "market_type": "perpetual", "instrument": "BTCUSDT",
        "funding_provider": "TestVenue", "funding_interval_seconds": 28800,
        "funding_authorization": {"status": "approved", "authorization_reference": "written-venue-permission"},
        "liquidation_rules": {"margin_mode": "isolated", "initial_margin_rate": 0.1,
                              "maintenance_margin_rate": 0.005, "liquidation_fee_rate": 0.005,
                              "max_leverage": 10},
        "funding_rate_series": [
            {"timestamp": "2026-01-02T00:00:00+00:00", "rate": float("nan"), "mark_price": 100,
             "index_price": 100, "source": "TestVenue", "instrument": "BTCUSDT"}
        ],
    }
    result = calculate_market_cashflows("crypto", 1, 1, 1, 1, "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    assert result["cashflow"] == 0
    assert result["events_applied"] == 0
    assert result["warnings"]



def test_fx_rollover_is_skipped_without_broker_authorization():
    context = {"rollover_events": [{
        "timestamp": "2026-01-02T00:00:00+00:00",
        "cash_per_unit_long": -0.1, "cash_per_unit_short": 0.04,
    }]}
    result = calculate_market_cashflows("forex", 1, 100, 1, 1,
        "2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00+00:00", context)
    assert result["cashflow"] == 0
    assert result["events_applied"] == 0
    assert result["warnings"]



def test_spot_context_cannot_apply_perpetual_funding_cashflows():
    context = {"market_type": "spot", "funding_rate_series": [{
        "timestamp": "2026-01-02T00:00:00Z", "rate": 0.001,
        "mark_price": 100, "index_price": 100,
        "source": "TestVenue", "instrument": "BTCUSDT",
    }]}
    result = calculate_market_cashflows("crypto", 1, 1, 1, 1,
        "2026-01-01T00:00:00Z", "2026-01-03T00:00:00Z", context)
    assert result["cashflow"] == 0
    assert result["events_applied"] == 0
    assert result["warnings"]



def test_futures_roll_transition_is_not_misapplied_as_cashflow():
    context = {"continuous_contract": True, "roll_events": [{
        "timestamp": "2026-03-10T15:00:00Z",
        "cash_per_unit_long": -10, "cash_per_unit_short": -10,
    }]}
    result = calculate_market_cashflows("futures", 1, 1, 1, 1,
        "2026-03-01T00:00:00Z", "2026-03-20T00:00:00Z", context)
    assert result["cashflow"] == 0
    assert result["events_applied"] == 0
    assert any("not cashflows" in warning for warning in result["warnings"])
