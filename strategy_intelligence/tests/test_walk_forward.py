import math
import pytest
from app.walk_forward import run_rolling_validation

def make_bars(n=180):
    bars = []
    previous = 100.0
    for i in range(n):
        close = 100 + 0.04 * i + 4 * math.sin(i / 6.0)
        open_price = previous
        bars.append({
            "timestamp": f"2026-02-{1 + i // 24:02d}T{(i % 24):02d}:00:00+00:00",
            "open": open_price, "high": max(open_price, close) + 0.8,
            "low": min(open_price, close) - 0.8, "close": close, "volume": 1000,
        })
        previous = close
    return bars

def payload():
    return {
        "strategy_family": "breakout", "market": "gold", "symbol": "XAUUSD",
        "timeframe": "1h", "direction": "both",
        "market_context": {"instrument_type": "spot", "quote_currency": "USD", "account_currency": "USD",
            "tick_size": 0.01, "contract_multiplier": 1, "quote_to_account_rate": 1,
            "quantity_step": 0.01, "minimum_quantity": 0.01},
        "bars": make_bars(), "lookback": 10, "atr_period": 10, "stop_atr": 2,
        "reward_risk": 2, "fee_bps": 5, "slippage_bps": 2,
        "initial_equity": 10000, "risk_fraction": 0.005,
    }

def test_rolling_validation_uses_non_overlapping_oos_windows():
    result = run_rolling_validation(payload(), folds=3)
    assert len(result["folds"]) == 3
    assert result["is_trade_recommendation"] is False
    for previous, current in zip(result["folds"], result["folds"][1:]):
        assert previous["oos_end"] < current["oos_start"]
    assert result["metrics"]["closed_trades"] == sum(
        fold["closed_trades"] for fold in result["folds"]
    )

def test_rolling_validation_rejects_too_short_history():
    data = payload()
    data["bars"] = make_bars(100)
    with pytest.raises(ValueError):
        run_rolling_validation(data, folds=3)



def test_rolling_validation_requires_authorized_timestamp_covered_costs():
    result = run_rolling_validation(payload(), folds=3)
    assert result["metrics"]["provider_cost_coverage_complete"] is False
    assert result["evaluation"]["status"] == "manual_review"
    assert all(fold["provider_cost_coverage_complete"] is False for fold in result["folds"])



def test_static_authorized_cost_snapshot_is_not_historical_forward_coverage():
    data = payload()
    data["market_context"]["execution_costs"] = {
        "spread_bps": 2, "commission_bps": 1, "slippage_bps": 1, "market_impact_bps": 0,
        "source": "licensed static snapshot", "as_of": "2026-02-08T23:00:00Z",
        "cost_basis": "per_fill_bps",
        "authorization": {"status": "approved", "authorization_reference": "written-provider-permission"},
    }
    result = run_rolling_validation(data, folds=3)
    assert result["metrics"]["provider_cost_coverage_complete"] is False
    assert result["evaluation"]["status"] == "manual_review"



def test_oos_drawdown_is_fold_local_and_pre_oos_positions_do_not_carry():
    result = run_rolling_validation(payload(), folds=3)
    assert result["metrics"]["max_drawdown_method"] == "maximum_across_folds_oos_closed_trade_equity_only"
    assert result["metrics"]["max_drawdown_pct"] == max(
        fold["max_drawdown_pct_oos_closed_trade_equity"] for fold in result["folds"]
    )
    assert all(fold["pre_oos_positions_carried_into_fold"] == 0 for fold in result["folds"])
    assert all("bar_close_drawdown_full_window_diagnostic_pct" in fold for fold in result["folds"])
