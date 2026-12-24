"""Conservative evidence gates; this never labels a strategy profitable."""
def evaluate_metrics(metrics: dict) -> dict:
    oos = metrics.get("out_of_sample") or {}
    total = int(metrics.get("closed_trades") or 0)
    oos_n = int(oos.get("closed_trades") or 0)
    pf = oos.get("profit_factor")
    expectancy = oos.get("expectancy_r")
    drawdown = metrics.get("max_drawdown_pct")

    if total < 30 or oos_n < 10:
        status = "insufficient_sample"
        reasons = ["Need at least 30 closed trades overall and 10 closed out-of-sample trades."]
    elif pf is None or pf == "infinite" or expectancy is None or drawdown is None:
        status = "manual_review"
        reasons = ["Metrics are incomplete or profit factor is undefined; inspect raw trades."]
    elif pf <= 1.0 or expectancy <= 0:
        status = "reject_for_review"
        reasons = ["Out-of-sample expectancy is not positive or profit factor is not above 1."]
    elif pf >= 1.10 and expectancy > 0 and drawdown < 15:
        status = "promising_candidate_requires_forward_test"
        reasons = ["Out-of-sample metrics pass preliminary gates; forward paper testing is still required."]
    else:
        status = "manual_review"
        reasons = ["Mixed evidence; do not promote without deeper regime and cost analysis."]

    return {
        "status": status,
        "is_trade_recommendation": False,
        "thresholds": {
            "minimum_closed_trades": 30,
            "minimum_out_of_sample_trades": 10,
            "minimum_out_of_sample_profit_factor": 1.10,
            "maximum_realized_drawdown_pct": 15.0,
        },
        "reasons": reasons,
    }
