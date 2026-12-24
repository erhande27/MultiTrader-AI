from app.execution_costs import calculate_execution_pnl, validate_execution_costs
from app.position_sizing import build_sizing, calculate_trade_pnl

def config():
    return {
        "spread_bps": 2.0,
        "commission_bps": 1.0,
        "slippage_bps": 1.5,
        "market_impact_bps": 0.5,
        "source": "licensed venue cost snapshot",
        "as_of": "2026-12-23T00:00:00Z",
        "cost_basis": "per_fill_bps",
        "max_age_seconds": 86400,
    }

def test_provider_execution_costs_are_applied_to_both_fills():
    sizing = build_sizing(10000, 0.01, 2, {
        "contract_multiplier": 1, "quote_to_account_rate": 1,
        "quantity_step": 1, "minimum_quantity": 1,
    })
    pnl, detail = calculate_execution_pnl(100, 102, 1, sizing, 5, 2, {"execution_costs": config()})
    # Notional = 202; per-fill cost = 1 bp half-spread + 1 + 1.5 + 0.5 = 4 bps.
    assert round(detail["cost"], 4) == round(202 * sizing["quantity"] * 0.0004, 4)
    assert round(pnl, 4) == round(2 * sizing["quantity"] - detail["cost"], 4)
    assert detail["model"] == "provider_supplied_static_two_sided"

def test_missing_provenance_falls_back_and_warns():
    assert not validate_execution_costs({**config(), "source": ""})
    sizing = build_sizing(10000, 0.01, 2, {})
    _, detail = calculate_execution_pnl(100, 102, 1, sizing, 5, 2, {})
    assert detail["model"] == "legacy_bps_fallback"
    assert detail["warning"]

def test_invalid_negative_execution_cost_is_rejected():
    assert not validate_execution_costs({**config(), "spread_bps": -1})


def test_historical_cost_schedule_uses_distinct_entry_and_exit_observations():
    sizing = build_sizing(10000, 0.01, 2, {
        "contract_multiplier": 1, "quote_to_account_rate": 1,
        "quantity_step": 1, "minimum_quantity": 1,
    })
    historical = {
        "source": "licensed historical venue feed",
        "as_of": "2026-12-23T10:00:00Z",
        "cost_basis": "per_fill_bps",
        "max_age_seconds": 3600,
        "observations": [
            {"timestamp": "2026-12-23T09:00:00Z", "spread_bps": 2, "commission_bps": 1,
             "slippage_bps": 1, "market_impact_bps": 0},
            {"timestamp": "2026-12-23T10:00:00Z", "spread_bps": 4, "commission_bps": 1,
             "slippage_bps": 2, "market_impact_bps": 1},
        ],
    }
    pnl, detail = calculate_execution_pnl(
        100, 102, 1, sizing, 5, 2, {"execution_costs": historical},
        "2026-12-23T09:30:00Z", "2026-12-23T10:30:00Z",
    )
    assert round(detail["entry_cost"], 4) == 1.5
    assert round(detail["exit_cost"], 4) == 3.06
    assert round(detail["cost"], 4) == 4.56
    assert detail["model"] == "provider_supplied_historical_two_sided"
    gross = calculate_trade_pnl(100, 102, 1, sizing, 0, 0)
    assert round(pnl, 4) == round(gross - 4.56, 4)


def test_historical_cost_schedule_rejects_stale_observation():
    sizing = build_sizing(10000, 0.01, 2, {})
    historical = {
        "source": "licensed feed", "as_of": "2026-12-23T09:00:00Z",
        "cost_basis": "per_fill_bps", "max_age_seconds": 60,
        "observations": [
            {"timestamp": "2026-12-23T09:00:00Z", "spread_bps": 2, "commission_bps": 1,
             "slippage_bps": 1, "market_impact_bps": 0},
        ],
    }
    _, detail = calculate_execution_pnl(
        100, 102, 1, sizing, 5, 2, {"execution_costs": historical},
        "2026-12-23T09:30:00Z", "2026-12-23T09:31:00Z",
    )
    assert detail["model"] == "legacy_bps_fallback"
    assert "observation" in detail["warning"]


def test_historical_cost_schedule_requires_strictly_increasing_timestamps():
    historical = {
        "source": "licensed feed", "as_of": "2026-12-23T09:00:00Z",
        "cost_basis": "per_fill_bps", "max_age_seconds": 3600,
        "observations": [
            {"timestamp": "2026-12-23T09:00:00Z", "spread_bps": 2, "commission_bps": 1,
             "slippage_bps": 1, "market_impact_bps": 0},
            {"timestamp": "2026-12-23T09:00:00Z", "spread_bps": 2, "commission_bps": 1,
             "slippage_bps": 1, "market_impact_bps": 0},
        ],
    }
    assert not validate_execution_costs(historical)



def test_market_specific_execution_costs_require_authorization():
    sizing = build_sizing(10000, 0.01, 2, {})
    _, detail = calculate_execution_pnl(
        100, 102, 1, sizing, 5, 2, {"execution_costs": config()},
        "2026-12-23T09:00:00Z", "2026-12-23T10:00:00Z", market="forex",
    )
    assert detail["model"] == "legacy_bps_fallback"
    assert "authorization" in detail["warning"]


def test_market_specific_execution_costs_use_provider_data_when_authorized():
    sizing = build_sizing(10000, 0.01, 2, {})
    authorized = {
        **config(),
        "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"},
    }
    _, detail = calculate_execution_pnl(
        100, 102, 1, sizing, 5, 2, {"execution_costs": authorized},
        "2026-12-23T09:00:00Z", "2026-12-23T10:00:00Z", market="forex",
    )
    assert detail["model"] == "provider_supplied_static_two_sided"



def test_execution_costs_require_explicit_per_fill_bps_basis():
    assert not validate_execution_costs({key: value for key, value in config().items() if key != "cost_basis"})


def test_historical_cost_observations_cannot_postdate_as_of():
    historical = {
        "source": "licensed feed", "as_of": "2026-12-23T09:00:00Z",
        "cost_basis": "per_fill_bps", "max_age_seconds": 3600,
        "observations": [{
            "timestamp": "2026-12-23T10:00:00Z", "spread_bps": 2, "commission_bps": 1,
            "slippage_bps": 1, "market_impact_bps": 0,
        }],
    }
    assert not validate_execution_costs(historical)



def test_static_cost_snapshot_is_not_used_before_its_as_of_time_or_after_max_age():
    sizing = build_sizing(10000, 0.01, 2, {})
    snapshot = {
        **config(),
        "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"},
        "max_age_seconds": 3600,
    }
    _, before = calculate_execution_pnl(
        100, 102, 1, sizing, 5, 2, {"execution_costs": snapshot},
        "2026-12-22T23:00:00Z", "2026-12-22T23:30:00Z", market="forex",
    )
    _, stale = calculate_execution_pnl(
        100, 102, 1, sizing, 5, 2, {"execution_costs": snapshot},
        "2026-12-24T01:00:00Z", "2026-12-24T01:30:00Z", market="forex",
    )
    assert before["model"] == "legacy_bps_fallback"
    assert stale["model"] == "legacy_bps_fallback"
