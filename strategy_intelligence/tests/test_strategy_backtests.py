import math
from app.strategy_backtests import _ema, _rsi, run_strategy_backtest

def make_bars(n=260):
    bars = []
    previous = 100.0
    for i in range(n):
        close = 100 + 0.025 * i + 3.5 * math.sin(i / 7.0) + 1.2 * math.sin(i / 2.8)
        open_price = previous
        bars.append({
            "timestamp": f"2026-01-{1 + i // 24:02d}T{(i % 24):02d}:00:00+00:00",
            "open": open_price,
            "high": max(open_price, close) + 0.7,
            "low": min(open_price, close) - 0.7,
            "close": close,
            "volume": 1000,
        })
        previous = close
    return bars

def payload(family):
    return {
        "strategy_family": family, "market": "gold", "symbol": "XAUUSD",
        "timeframe": "1h", "direction": "both", "market_context": {
            "instrument_type": "spot", "quote_currency": "USD", "account_currency": "USD", "tick_size": 0.01,
            "contract_multiplier": 1, "quote_to_account_rate": 1,
            "quantity_step": 0.01, "minimum_quantity": 0.01,
        },
        "bars": make_bars(), "lookback": 20, "atr_period": 14,
        "stop_atr": 2.0, "reward_risk": 2.0, "fee_bps": 5.0,
        "slippage_bps": 2.0, "initial_equity": 10000, "risk_fraction": 0.005,
        "fast_period": 7, "slow_period": 21, "rsi_period": 10,
        "oversold": 30, "overbought": 70, "momentum_period": 8, "momentum_threshold_pct": 0.2,
        "scalp_max_holding_bars": 5,
        "order_flow_imbalance_threshold": 0.25,
        "order_flow_bars": [
            {"timestamp": bar["timestamp"], "buy_volume": 70 if i % 20 < 10 else 30,
             "sell_volume": 30 if i % 20 < 10 else 70}
            for i, bar in enumerate(make_bars())
        ],
    }

def test_ema_and_rsi_return_warmup_then_values():
    values = [float(i) for i in range(1, 40)]
    ema = _ema(values, 5)
    rsi = _rsi(values, 5)
    assert all(value is None for value in ema[:4])
    assert ema[4] is not None
    assert all(value is None for value in rsi[:5])
    assert rsi[5] == 100.0

def test_trend_following_engine_returns_oos_metrics_and_next_bar_entries():
    result = run_strategy_backtest(payload("trend_following"))
    assert result["metrics"]["strategy_family"] == "trend_following"
    assert result["metrics"]["sizing_mode"] == "contract_aware"
    assert "out_of_sample" in result["metrics"]
    assert result["metrics"]["drawdown_method"] == "bar_close_mark_to_market"

    assert "next candle open" in result["metrics"]["assumptions"][0]
    assert all(trade["entry_index"] > 0 for trade in result["trades"])

def test_mean_reversion_engine_returns_oos_metrics():
    result = run_strategy_backtest(payload("mean_reversion"))
    assert result["metrics"]["strategy_family"] == "mean_reversion"
    assert "out_of_sample" in result["metrics"]
    assert result["metrics"]["max_drawdown_pct"] >= 0


def test_momentum_engine_uses_roc_signals_and_oos_metrics():
    result = run_strategy_backtest(payload("momentum"))
    assert result["metrics"]["strategy_family"] == "momentum"
    assert "out_of_sample" in result["metrics"]
    assert all(trade["side"] in ("long", "short") for trade in result["trades"])


def test_strategy_request_rejects_invalid_ema_order():
    import pytest
    from pydantic import ValidationError
    from app.schemas import StrategyBacktestRequest
    data = payload("trend_following")
    data["fast_period"], data["slow_period"] = 30, 10
    with pytest.raises(ValidationError):
        StrategyBacktestRequest(**data)

def test_strategy_request_accepts_momentum_parameters():
    from app.schemas import StrategyBacktestRequest
    request = StrategyBacktestRequest(**payload("momentum"))
    assert request.strategy_family == "momentum"
    assert request.momentum_period == 8


def test_scalping_engine_is_bounded_by_holding_period():
    data = payload("scalping")
    data["timeframe"] = "5m"
    result = run_strategy_backtest(data)
    assert result["metrics"]["strategy_family"] == "scalping"
    assert all(
        trade.get("exit_reason") == "time_exit"
        or trade["exit_index"] - trade["entry_index"] <= 5
        for trade in result["trades"]
    )

def test_scalping_request_rejects_hourly_timeframe():
    import pytest
    from pydantic import ValidationError
    from app.schemas import StrategyBacktestRequest
    with pytest.raises(ValidationError):
        StrategyBacktestRequest(**payload("scalping"))


def test_order_flow_engine_uses_aggressor_volume_imbalance():
    result = run_strategy_backtest(payload("order_flow"))
    assert result["metrics"]["strategy_family"] == "order_flow"
    assert "out_of_sample" in result["metrics"]
    assert result["metrics"]["sizing_mode"] == "contract_aware"

def test_order_flow_request_requires_timestamp_aligned_volume_bars():
    import pytest
    from pydantic import ValidationError
    from app.schemas import StrategyBacktestRequest
    data = payload("order_flow")
    data["order_flow_bars"][0]["timestamp"] = "2026-02-01T00:00:00+00:00"
    with pytest.raises(ValidationError):
        StrategyBacktestRequest(**data)


def test_crypto_funding_cashflows_are_attached_to_backtest_trades():
    data = payload("momentum")
    data["market"] = "crypto"
    data["market_context"]["venue"] = "test-exchange"
    data["market_context"]["market_type"] = "perpetual"
    data["market_context"]["instrument"] = "BTCUSD"
    data["market_context"]["funding_provider"] = "test-exchange"
    data["market_context"]["funding_interval_seconds"] = 28800
    data["market_context"]["funding_authorization"] = {
        "status": "approved", "authorization_reference": "test-venue-permission"
    }
    data["market_context"]["liquidation_rules"] = {
        "margin_mode": "isolated", "initial_margin_rate": 0.1,
        "maintenance_margin_rate": 0.005, "liquidation_fee_rate": 0.005,
        "max_leverage": 10,
    }
    data["market_context"]["funding_rate_series"] = [
        {"timestamp": bar["timestamp"], "rate": 0.0001, "mark_price": bar["close"],
         "index_price": bar["close"], "source": "test-exchange", "instrument": "BTCUSD"}
        for bar in data["bars"]
    ]
    result = run_strategy_backtest(data)
    assert result["trades"]
    assert all("holding_cashflow" in trade for trade in result["trades"])
    assert any(trade["holding_cashflow_events"] > 0 for trade in result["trades"])



def test_scalping_request_rejects_invalid_ema_order():
    import pytest
    from pydantic import ValidationError
    from app.schemas import StrategyBacktestRequest
    data = payload("scalping")
    data["timeframe"] = "5m"
    data["fast_period"], data["slow_period"] = 30, 10
    with pytest.raises(ValidationError):
        StrategyBacktestRequest(**data)


def test_strategy_engine_does_not_reenter_from_the_exit_candle_signal():
    result = run_strategy_backtest(payload("trend_following"))
    assert result["trades"]
    closed = [trade for trade in result["trades"] if not trade.get("open_at_end")]
    for previous, current in zip(closed, closed[1:]):
        assert current["entry_index"] > previous["exit_index"] + 1


def test_strategy_engine_respects_oos_trade_start_boundary():
    data = payload("trend_following")
    data["trade_start_index"] = 160
    result = run_strategy_backtest(data)
    assert all(trade["entry_index"] >= 161 for trade in result["trades"])


def test_normalized_sizing_is_explicitly_not_comparison_ready():
    from app.position_sizing import build_sizing
    sizing = build_sizing(10000, 0.005, 2.0, {})
    assert sizing["can_trade"] is True
    assert sizing["sizing_mode"] == "normalized_risk_unit"
    assert sizing["comparison_ready"] is False


def test_ema_prefix_is_unchanged_by_future_prices():
    values = [100.0 + (i * 0.2) + (3.0 if i % 7 == 0 else 0.0) for i in range(80)]
    full = _ema(values, 9)
    for cut in (20, 35, 60):
        prefix = _ema(values[:cut], 9)
        assert prefix == full[:cut]


def test_entry_uses_next_open_and_same_bar_stop_has_priority(monkeypatch):
    from app import strategy_backtests as engine

    bars = []
    for i in range(10):
        open_price = 100.0
        high = 100.2
        low = 99.8
        close = 100.0
        if i == 7:
            # The entry candle touches both the stop and target.
            high, low = 102.5, 97.5
        bars.append({
            "timestamp": f"2026-03-01T{ i:02d}:00:00+00:00",
            "open": open_price, "high": high, "low": low,
            "close": close, "volume": 1000,
        })

    def fixed_atr(_bars, _period):
        return [None] * 6 + [1.0] * 4

    def controlled_ema(_values, period):
        if period == 2:
            return [None] * 5 + [0.0, 2.0, 2.0, 2.0, 2.0]
        return [None] * 5 + [1.0, 1.0, 1.0, 1.0, 1.0]

    monkeypatch.setattr(engine, "_atr", fixed_atr)
    monkeypatch.setattr(engine, "_ema", controlled_ema)

    data = payload("trend_following")
    data.update({
        "bars": bars, "atr_period": 5, "fast_period": 2, "slow_period": 3,
        "stop_atr": 1.0, "reward_risk": 2.0,
    })
    result = run_strategy_backtest(data)

    assert result["trades"]
    trade = result["trades"][0]
    # Signal closes on bar 6; the fill is scheduled for bar 7 open.
    assert trade["entry_index"] == 7
    assert trade["exit_index"] == 7
    assert trade["exit_reason"] == "stop"
