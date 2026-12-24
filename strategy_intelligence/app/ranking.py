"""Evidence-first backtest ranking; never a trading recommendation."""
import json
from .evaluation import evaluate_metrics

STATUS_ORDER = {
    "promising_candidate_requires_forward_test": 0,
    "manual_review": 1,
    "insufficient_sample": 2,
    "reject_for_review": 3,
}

def rank_backtests(rows):
    ranked = []
    for row in rows:
        metrics_value = row["metrics"]
        metrics = json.loads(metrics_value) if isinstance(metrics_value, str) else metrics_value
        evaluation = evaluate_metrics(metrics)
        market_readiness = metrics.get("market_data_validation") or {"ready": False, "missing": ["market_context_not_recorded"]}
        if not market_readiness.get("ready"):
            evaluation["status"] = "manual_review"
            evaluation["reasons"].append("Market-specific instrument and cost context is incomplete.")
        oos = metrics.get("out_of_sample") or {}
        ranked.append({
            "backtest_id": row["id"],
            "created_at": row["created_at"],
            "market": row["market"],
            "symbol": row["symbol"],
            "timeframe": row["timeframe"],
            "status": evaluation["status"],
            "is_trade_recommendation": False,
            "closed_trades": metrics.get("closed_trades", 0),
            "out_of_sample": oos,
            "max_drawdown_pct": metrics.get("max_drawdown_pct"),
            "market_data_ready": bool(market_readiness.get("ready")),
            "market_data_missing": market_readiness.get("missing", []),
            "reasons": evaluation["reasons"],
        })

    def sort_key(item):
        oos = item["out_of_sample"]
        pf = oos.get("profit_factor")
        expectancy = oos.get("expectancy_r")
        drawdown = item.get("max_drawdown_pct")
        # Missing or infinite values are never rewarded as evidence.
        pf_value = pf if isinstance(pf, (int, float)) else -1
        exp_value = expectancy if isinstance(expectancy, (int, float)) else -999
        dd_value = drawdown if isinstance(drawdown, (int, float)) else 999
        return (
            STATUS_ORDER.get(item["status"], 99),
            -pf_value,
            -exp_value,
            dd_value,
            -item["closed_trades"],
        )

    ranked.sort(key=sort_key)
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index
    return {
        "items": ranked,
        "basis": ["evidence_gate_status", "out_of_sample_profit_factor",
                  "out_of_sample_expectancy_r", "realized_max_drawdown",
                  "closed_trade_count"],
        "note": "Research ordering only; not a forecast, profitability claim, or trade recommendation.",
    }
