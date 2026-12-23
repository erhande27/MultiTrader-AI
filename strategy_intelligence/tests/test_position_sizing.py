from app.position_sizing import build_sizing, calculate_trade_pnl

def test_contract_aware_quantity_matches_cash_risk():
    sizing = build_sizing(10000, 0.01, 2, {
        "contract_multiplier": 50, "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1
    })
    assert sizing["sizing_mode"] == "contract_aware"
    assert sizing["risk_cash"] == 100
    assert sizing["quantity"] == 1

def test_contract_aware_stop_loss_matches_cash_risk_before_costs():
    sizing = build_sizing(10000, 0.01, 2, {
        "contract_multiplier": 50, "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1
    })
    pnl = calculate_trade_pnl(100, 98, 1, sizing, 0, 0)
    assert pnl == -100

def test_contract_aware_pnl_charges_two_sided_notional_costs():
    sizing = build_sizing(10000, 0.01, 2, {
        "contract_multiplier": 50, "quote_to_account_rate": 1, "quantity_step": 1, "minimum_quantity": 1
    })
    pnl = calculate_trade_pnl(100, 102, 1, sizing, 1, 0)
    assert round(pnl, 2) == 98.99

def test_missing_contract_context_uses_non_promotable_normalized_mode():
    sizing = build_sizing(10000, 0.01, 2, {})
    assert sizing["sizing_mode"] == "normalized_risk_unit"
    assert sizing["quantity"] is None
    assert calculate_trade_pnl(100, 98, 1, sizing, 0, 0) == -100


def test_contract_quantity_below_minimum_is_skipped():
    sizing = build_sizing(100, 0.01, 100, {
        "contract_multiplier": 1000, "quote_to_account_rate": 1,
        "quantity_step": 1, "minimum_quantity": 1,
    })
    assert sizing["sizing_mode"] == "below_minimum_quantity"
    assert sizing["can_trade"] is False
