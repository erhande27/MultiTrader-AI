from app.market_validation import assess_market_context, validation_profiles

def test_profiles_cover_all_five_market_families():
    assert set(validation_profiles()) == {"gold", "forex", "crypto", "equities", "futures"}

def test_futures_require_contract_specification_and_roll_method():
    result = assess_market_context("futures", {
        "exchange": "CME", "account_currency": "USD", "contract_multiplier": 50, "tick_size": 0.25, "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1
    })
    assert result["ready"] is False
    assert "roll_method" in result["missing"]

def test_crypto_perpetual_requires_funding_series():
    result = assess_market_context("crypto", {
        "venue": "demo", "account_currency": "USDT", "market_type": "perpetual", "quote_currency": "USDT",
        "contract_multiplier": 1, "quote_to_account_rate": 1, "quantity_step": 0.001, "minimum_quantity": 0.001
    })
    assert "funding_rate_series" in result["missing"]

def test_complete_fx_context_passes_readiness_check():
    result = assess_market_context("forex", {
        "base_currency": "EUR", "account_currency": "USD", "quote_currency": "USD", "pip_size": 0.0001, "lot_size": 100000,
        "contract_multiplier": 100000, "quote_to_account_rate": 1, "quantity_step": 0.01, "minimum_quantity": 0.01,
        "execution_costs": {"spread_bps": 1.2, "commission_bps": 0.5, "slippage_bps": 0.8,
                            "market_impact_bps": 0.2, "source": "broker schedule", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400,
                            "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}}
    })
    assert result["ready"] is True


def test_equities_requires_split_adjusted_history():
    result = assess_market_context("equities", {
        "exchange": "NASDAQ", "account_currency": "USD", "adjusted_for_splits": False, "dividend_policy": "reinvested"
    })
    assert result["ready"] is False
    assert "adjusted_for_splits" in result["missing"]

def test_market_context_rejects_zero_tick_size():
    result = assess_market_context("futures", {
        "exchange": "CME", "contract_multiplier": 50, "tick_size": 0, "roll_method": "back_adjusted",
        "quote_to_account_rate": 1
    })
    assert result["ready"] is False
    assert "tick_size" in result["missing"]


def test_crypto_perpetual_requires_nonempty_funding_events():
    result = assess_market_context("crypto", {
        "venue": "test", "market_type": "perpetual", "quote_currency": "USDT",
        "account_currency": "USDT", "contract_multiplier": 1,
        "quote_to_account_rate": 1, "quantity_step": 0.001, "minimum_quantity": 0.001,
        "funding_rate_series": [],
    })
    assert "funding_rate_series" in result["missing"]

def test_equity_cashflow_dividend_policy_requires_events():
    result = assess_market_context("equities", {
        "exchange": "NASDAQ", "account_currency": "USD", "adjusted_for_splits": True,
        "dividend_policy": "cashflow", "contract_multiplier": 1,
        "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1,
        "dividend_events": [],
    })
    assert "dividend_events" in result["missing"]

def test_futures_continuous_contract_requires_roll_events():
    result = assess_market_context("futures", {
        "exchange": "CME", "account_currency": "USD", "contract_multiplier": 50,
        "tick_size": 0.25, "roll_method": "back_adjusted",
        "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1,
        "continuous_contract": True, "roll_events": [],
    })
    assert "roll_events" in result["missing"]


def test_each_market_exposes_specific_simulation_data_gaps():
    for market in ("gold", "forex", "crypto", "equities", "futures"):
        result = assess_market_context(market, {})
        assert result["simulation_complete"] is False
        assert len(result["simulation_gaps"]) >= 5
    assert any("delisted" in item for item in assess_market_context("equities", {})["simulation_gaps"])
    assert any("funding" in item for item in assess_market_context("crypto", {})["simulation_gaps"])
    assert any("expiry" in item for item in assess_market_context("futures", {})["simulation_gaps"])


def test_validation_profile_api_exposes_market_specific_requirements():
    profiles = validation_profiles()
    assert all(profiles[market]["simulation_requirements"] for market in profiles)
    assert "point-in-time constituent universe including delisted securities" in profiles["equities"]["simulation_requirements"]



def test_fx_rollover_requires_broker_source_authorization_and_dated_events():
    context = {
        "base_currency": "EUR", "account_currency": "USD", "quote_currency": "USD",
        "pip_size": 0.0001, "lot_size": 100000, "contract_multiplier": 100000,
        "quote_to_account_rate": 1, "quantity_step": 0.01, "minimum_quantity": 0.01,
        "execution_costs": {"spread_bps": 1.2, "commission_bps": 0.5, "slippage_bps": 0.8,
                            "market_impact_bps": 0.2, "source": "broker", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400,
                            "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}},
        "rollover_required": True, "rollover_provider": "TestBroker",
        "rollover_instrument": "EURUSD",
        "rollover_authorization": {"status": "approved", "authorization_reference": "written-permission"},
        "rollover_events": [{
            "timestamp": "2026-12-23T22:00:00Z", "cash_per_unit_long": -0.0001,
            "cash_per_unit_short": 0.00002, "currency": "USD", "days_charged": 3,
            "source": "TestBroker",
        }],
    }
    assert assess_market_context("forex", context)["ready"] is True
    context["rollover_authorization"] = {}
    result = assess_market_context("forex", context)
    assert result["ready"] is False
    assert any("rollover_events" in item for item in result["missing"])



def test_crypto_spot_profile_rejects_derivative_funding_fields():
    base = {
        "venue": "Kraken", "market_type": "spot", "quote_currency": "USD",
        "account_currency": "USD", "contract_multiplier": 1,
        "quote_to_account_rate": 1, "quantity_step": 0.0001, "minimum_quantity": 0.0001,
        "execution_costs": {"spread_bps": 2, "commission_bps": 1, "slippage_bps": 1,
                            "market_impact_bps": 0, "source": "spot venue", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400, "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}},
    }
    assert assess_market_context("crypto", base)["ready"] is True
    base["funding_rate_series"] = [{"timestamp": "2026-12-23T08:00:00Z", "rate": 0.001,
                                    "mark_price": 100, "index_price": 100,
                                    "source": "Kraken", "instrument": "BTCUSD"}]
    assert assess_market_context("crypto", base)["ready"] is False


def test_crypto_dated_future_requires_expiry_settlement_and_margin_rules():
    context = {
        "venue": "ExampleVenue", "market_type": "dated_future",
        "quote_currency": "USD", "account_currency": "USD",
        "contract_multiplier": 1, "quote_to_account_rate": 1,
        "quantity_step": 1, "minimum_quantity": 1,
        "execution_costs": {"spread_bps": 1, "commission_bps": 1, "slippage_bps": 1,
                            "market_impact_bps": 0, "source": "future venue", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400, "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}},
        "expiry": "2027-03-26T08:00:00Z", "settlement_method": "cash",
        "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.05},
    }
    assert assess_market_context("crypto", context)["ready"] is True
    context.pop("expiry")
    assert assess_market_context("crypto", context)["ready"] is False


def test_crypto_perpetual_requires_authorized_funding_mark_index_and_liquidation_rules():
    context = {
        "venue": "ExampleVenue", "market_type": "perpetual",
        "quote_currency": "USDT", "account_currency": "USDT",
        "contract_multiplier": 1, "quote_to_account_rate": 1,
        "quantity_step": 0.001, "minimum_quantity": 0.001,
        "execution_costs": {"spread_bps": 1, "commission_bps": 1, "slippage_bps": 1,
                            "market_impact_bps": 0, "source": "perp venue", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400, "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}},
        "instrument": "BTCUSDT", "funding_provider": "ExampleVenue",
        "funding_interval_seconds": 28800,
        "funding_authorization": {"status": "approved", "authorization_reference": "written-permission"},
        "liquidation_rules": {"margin_mode": "isolated", "initial_margin_rate": 0.1,
                              "maintenance_margin_rate": 0.005, "liquidation_fee_rate": 0.005,
                              "max_leverage": 10},
        "funding_rate_series": [{
            "timestamp": "2026-12-23T08:00:00Z", "rate": 0.0001,
            "mark_price": 90000, "index_price": 89990,
            "source": "ExampleVenue", "instrument": "BTCUSDT",
        }],
    }
    assert assess_market_context("crypto", context)["ready"] is True
    context["funding_authorization"] = {}
    assert assess_market_context("crypto", context)["ready"] is False



def test_equity_readiness_requires_authorized_corporate_actions_and_delisted_coverage():
    from app.equity_corporate_actions import normalize_equity_corporate_actions
    corporate = normalize_equity_corporate_actions(
        [{"event_type": "split", "effective_date": "2026-06-01", "symbol": "ABC",
          "split_ratio": 2.0, "source": "TestData"}],
        "TestData", "ABC",
        {"status": "approved", "authorization_reference": "written-provider-permission"},
        True, True, "event_adjusted", "split-pipeline-v1", "USD",
        delisted_universe_reference="point-in-time-universe-2026",
        universe_as_of="2026-12-23",
    )
    context = {
        "exchange": "NASDAQ", "account_currency": "USD", "contract_multiplier": 1,
        "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1,
        "dividend_policy": "adjusted_total_return",
        "execution_costs": {"spread_bps": 1, "commission_bps": 1, "slippage_bps": 1,
                            "market_impact_bps": 0, "source": "broker", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400, "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}},
        **corporate,
    }
    assert assess_market_context("equities", context)["ready"] is True
    context["delisted_universe_covered"] = False
    result = assess_market_context("equities", context)
    assert result["ready"] is False
    assert any("corporate_action_provenance" in item for item in result["missing"])



def test_futures_single_contract_requires_authorized_lifecycle_and_margin_metadata():
    from app.futures_contracts import normalize_futures_contract_context
    contract = {
        "root_symbol": "ES", "contract_symbol": "ESH27",
        "contract_expiry": "2027-03-19", "first_notice_date": "2027-03-01",
        "last_trade_date": "2027-03-19", "settlement_method": "cash",
        "quote_currency": "USD", "tick_size": 0.25, "tick_value": 12.5,
        "contract_multiplier": 50,
        "margin_rules": {"initial_margin_rate": 0.1, "maintenance_margin_rate": 0.08},
    }
    context = normalize_futures_contract_context(
        contract, "CME", "CME",
        {"status": "approved", "authorization_reference": "exchange-spec-ref"},
    )
    context.update({
        "account_currency": "USD", "quote_to_account_rate": 1,
        "quantity_step": 1, "minimum_quantity": 1,
        "execution_costs": {"spread_bps": 1, "commission_bps": 1, "slippage_bps": 1,
                            "market_impact_bps": 0, "source": "broker", "as_of": "2026-12-23", "cost_basis": "per_fill_bps", "max_age_seconds": 86400, "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"}},
    })
    assert assess_market_context("futures", context)["ready"] is True
    context["contract_spec_authorization"] = {}
    assert assess_market_context("futures", context)["ready"] is False



def test_all_market_cost_schedules_require_explicit_source_authorization():
    context = {
        "base_currency": "EUR", "account_currency": "USD", "quote_currency": "USD",
        "pip_size": 0.0001, "lot_size": 100000, "contract_multiplier": 100000,
        "quote_to_account_rate": 1, "quantity_step": 0.01, "minimum_quantity": 0.01,
        "execution_costs": {"spread_bps": 1.2, "commission_bps": 0.5, "slippage_bps": 0.8,
                            "market_impact_bps": 0.2, "source": "broker", "as_of": "2026-12-23",
                            "cost_basis": "per_fill_bps", "max_age_seconds": 86400,
                            "authorization": {"status": "approved", "authorization_reference": "written-permission"}},
    }
    assert assess_market_context("forex", context)["ready"] is True
    context["execution_costs"]["authorization"] = {}
    result = assess_market_context("forex", context)
    assert result["ready"] is False
    assert any("execution_costs" in item for item in result["missing"])
