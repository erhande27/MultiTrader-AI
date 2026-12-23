from app.execution_costs import calculate_execution_pnl, validate_execution_costs
from app.position_sizing import build_sizing

def config():
    return {
        "spread_bps": 2.0,
        "commission_bps": 1.0,
        "slippage_bps": 1.5,
        "market_impact_bps": 0.5,
        "source": "licensed venue cost snapshot",
        "as_of": "2026-12-23T00:00:00Z",
    }

def test_provider_execution_costs_are_applied_to_both_fills():
    sizing = build_sizing(10000, 0.01, 2, {
        "contract_multiplier": 1, "quote_to_account_rate": 1,
        "quantity_step": 1, "minimum_quantity": 1,
    })
    pnl, detail = calculate_execution_pnl(100, 102, 1, sizing, 5, 2, {"execution_costs": config()})
    # Notional = 202; per-fill cost = 2 bps half-spread + 1 + 1.5 + 0.5 = 5 bps.
    assert round(detail["cost"], 4) == round(202 * sizing["quantity"] * 0.0005, 4)
    assert round(pnl, 4) == round(2 * sizing["quantity"] - detail["cost"], 4)
    assert detail["model"] == "provider_supplied_two_sided"

def test_missing_provenance_falls_back_and_warns():
    assert not validate_execution_costs({**config(), "source": ""})
    sizing = build_sizing(10000, 0.01, 2, {})
    _, detail = calculate_execution_pnl(100, 102, 1, sizing, 5, 2, {})
    assert detail["model"] == "legacy_bps_fallback"
    assert detail["warning"]

def test_invalid_negative_execution_cost_is_rejected():
    assert not validate_execution_costs({**config(), "spread_bps": -1})
