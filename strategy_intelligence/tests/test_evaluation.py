from app.evaluation import evaluate_metrics

def test_evaluation_blocks_small_samples():
    result = evaluate_metrics({"closed_trades": 8, "out_of_sample": {"closed_trades": 3}})
    assert result["status"] == "insufficient_sample"
    assert result["is_trade_recommendation"] is False

def test_evaluation_requires_out_of_sample_edge():
    metrics = {"closed_trades": 50, "max_drawdown_pct": 8,
               "out_of_sample": {"closed_trades": 20, "profit_factor": 1.4, "expectancy_r": 0.2}}
    assert evaluate_metrics(metrics)["status"] == "promising_candidate_requires_forward_test"

def test_evaluation_rejects_negative_out_of_sample_expectancy():
    metrics = {"closed_trades": 50, "max_drawdown_pct": 8,
               "out_of_sample": {"closed_trades": 20, "profit_factor": 0.9, "expectancy_r": -0.1}}
    assert evaluate_metrics(metrics)["status"] == "reject_for_review"
