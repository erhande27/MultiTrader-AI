"""Expanding-window, non-overlapping out-of-sample stability checks.

Parameters are fixed across folds. This is not an optimization routine.
"""
from .evaluation import evaluate_metrics
from .backtest import run_breakout
from .strategy_backtests import run_strategy_backtest

def _summarize(trades):
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] < 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    return {
        "closed_trades": len(trades),
        "win_rate": round(len(wins) / len(trades), 4) if trades else None,
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss else (None if not gross_win else "infinite"),
        "net_pnl": round(sum(t["pnl"] for t in trades), 2),
        "expectancy_r": round(sum(t["r"] for t in trades) / len(trades), 4) if trades else None,
    }

def _closed_trade_drawdown(trades, initial_equity):
    equity = peak = float(initial_equity)
    max_drawdown = 0.0
    for trade in trades:
        equity += trade["pnl"]
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
    return round(max_drawdown * 100, 4)


def run_rolling_validation(payload: dict, folds: int = 3) -> dict:
    if not 2 <= folds <= 5:
        raise ValueError("folds must be between 2 and 5.")
    bars = payload["bars"]
    n = len(bars)
    if n < 60 + folds * 20:
        raise ValueError(f"At least {60 + folds * 20} bars are required for {folds} rolling folds.")
    family = payload.get("strategy_family", "breakout")
    engine = run_breakout if family == "breakout" else run_strategy_backtest
    boundaries = [int(n * (0.5 + 0.5 * index / folds)) for index in range(folds + 1)]
    all_oos_trades = []
    fold_results = []
    for index in range(folds):
        split_index, end_index = boundaries[index], boundaries[index + 1]
        if end_index - split_index < 20:
            raise ValueError("Each out-of-sample fold must contain at least 20 bars.")
        fold_payload = {**payload, "bars": bars[:end_index], "split_index": split_index, "trade_start_index": split_index}
        if family == "order_flow":
            fold_payload["order_flow_bars"] = payload["order_flow_bars"][:end_index]
        result = engine(fold_payload)
        oos_trades = [
            trade for trade in result["trades"]
            if trade.get("split") == "out_of_sample"
            and trade.get("entry_index", -1) >= split_index
            and not trade.get("open_at_end")
        ]
        all_oos_trades.extend(oos_trades)
        fold_metrics = _summarize(oos_trades)
        fold_cost_coverage = bool(oos_trades) and all(
            (trade.get("execution_costs") or {}).get("model", "") == "provider_supplied_historical_two_sided"
            for trade in oos_trades
        )
        fold_results.append({
            "fold": index + 1,
            "oos_start": bars[split_index]["timestamp"],
            "oos_end": bars[end_index - 1]["timestamp"],
            **fold_metrics,
            "provider_cost_coverage_complete": fold_cost_coverage,
            "execution_cost_fallback_trades": sum(
                1 for trade in oos_trades
                if (trade.get("execution_costs") or {}).get("model") == "legacy_bps_fallback"
            ),
            "max_drawdown_pct_oos_closed_trade_equity": _closed_trade_drawdown(oos_trades, payload["initial_equity"]),
            "bar_close_drawdown_full_window_diagnostic_pct": result["metrics"].get("max_drawdown_pct"),
            "pre_oos_positions_carried_into_fold": sum(1 for trade in result["trades"] if trade.get("entry_index", -1) < split_index and trade.get("exit_index", -1) >= split_index),
            "open_end_positions_excluded": sum(1 for trade in result["trades"] if trade.get("open_at_end")),
        })
    aggregate = _summarize(all_oos_trades)
    positive_folds = sum(1 for fold in fold_results if (fold["expectancy_r"] or 0) > 0)
    metrics = {
        "strategy_family": family,
        "closed_trades": aggregate["closed_trades"],
        "out_of_sample": aggregate,
        "max_drawdown_pct": max(
            (fold["max_drawdown_pct_oos_closed_trade_equity"] or 0 for fold in fold_results),
            default=0,
        ),
        "max_drawdown_method": "maximum_across_folds_oos_closed_trade_equity_only",
        "drawdown_limitations": "Closed-trade equity drawdown only; intratrade and bar-close open-position drawdown are not included in this OOS aggregate.",
        "positive_expectancy_folds": positive_folds,
        "fold_count": folds,
        "fold_consistency_ratio": round(positive_folds / folds, 4),
        "validation_method": "expanding_window_non_overlapping_oos_fixed_parameters",
        "provider_cost_coverage_complete": bool(all_oos_trades) and all(
            (trade.get("execution_costs") or {}).get("model", "") == "provider_supplied_historical_two_sided"
            for trade in all_oos_trades
        ),
        "comparison_grade_ready": bool(all_oos_trades) and all(trade.get("sizing_mode") == "contract_aware" for trade in all_oos_trades),
        "execution_cost_fallback_trades": sum(
            1 for trade in all_oos_trades
            if (trade.get("execution_costs") or {}).get("model") == "legacy_bps_fallback"
        ),
    }
    evaluation = evaluate_metrics(metrics)
    if not metrics["comparison_grade_ready"]:
        evaluation["status"] = "manual_review"
        evaluation["reasons"].append("One or more OOS trades lack contract-aware quantity sizing; normalized risk units are exploratory and not comparable.")
    if not metrics["provider_cost_coverage_complete"]:
        evaluation["status"] = "manual_review"
        evaluation["reasons"].append("One or more out-of-sample fills lack authorized, timestamp-covered provider execution-cost observations.")
    if positive_folds < max(1, (folds + 1) // 2):
        evaluation["status"] = "manual_review"
        evaluation["reasons"].append("Positive expectancy was not consistent across enough out-of-sample folds.")
    return {
        "metrics": metrics,
        "folds": fold_results,
        "evaluation": evaluation,
        "is_trade_recommendation": False,
        "note": "Fixed parameters; expanding training history; non-overlapping OOS windows. This is not parameter optimization or a guarantee of future performance.",
    }
