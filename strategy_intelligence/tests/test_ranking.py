from app.ranking import rank_backtests

def test_ranking_puts_evidence_candidate_before_insufficient_sample():
    rows = [
        {"id": 1, "created_at": "2026-01-01", "market": "gold", "symbol": "XAUUSD",
         "timeframe": "4h", "metrics": {"closed_trades": 4, "max_drawdown_pct": 2,
         "out_of_sample": {"closed_trades": 1, "profit_factor": 2.0, "expectancy_r": 0.5}}},
        {"id": 2, "created_at": "2026-01-02", "market": "forex", "symbol": "EURUSD",
         "timeframe": "1h", "metrics": {"closed_trades": 50, "max_drawdown_pct": 8,
         "out_of_sample": {"closed_trades": 20, "profit_factor": 1.4, "expectancy_r": 0.2}}},
    ]
    result = rank_backtests(rows)
    assert result["items"][0]["backtest_id"] == 2
    assert result["items"][0]["status"] == "promising_candidate_requires_forward_test"
    assert result["items"][0]["is_trade_recommendation"] is False

def test_ranking_does_not_reward_infinite_profit_factor():
    rows = [
        {"id": 1, "created_at": "2026-01-01", "market": "gold", "symbol": "XAUUSD",
         "timeframe": "4h", "metrics": {"closed_trades": 50, "max_drawdown_pct": 2,
         "out_of_sample": {"closed_trades": 20, "profit_factor": "infinite", "expectancy_r": 0.4}}},
        {"id": 2, "created_at": "2026-01-02", "market": "gold", "symbol": "GC",
         "timeframe": "1h", "metrics": {"closed_trades": 50, "max_drawdown_pct": 5,
         "out_of_sample": {"closed_trades": 20, "profit_factor": 1.3, "expectancy_r": 0.2}}},
    ]
    result = rank_backtests(rows)
    assert result["items"][0]["backtest_id"] == 2
