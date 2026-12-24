from math import isfinite
from .position_sizing import build_sizing, calculate_trade_pnl
from .cashflows import calculate_market_cashflows
from .execution_costs import calculate_execution_pnl

def _atr(bars, period):
    trs = []
    for i in range(1, len(bars)):
        b, prev = bars[i], bars[i-1]
        trs.append(max(b["high"] - b["low"], abs(b["high"] - prev["close"]), abs(b["low"] - prev["close"])))
    out = [None] * len(bars)
    if len(trs) < period:
        return out
    value = sum(trs[:period]) / period
    out[period] = value
    for i in range(period + 1, len(bars)):
        value = ((value * (period - 1)) + trs[i-1]) / period
        out[i] = value
    return out

def run_breakout(payload: dict) -> dict:
    bars = [b if isinstance(b, dict) else b.model_dump() for b in payload["bars"]]
    n = len(bars)
    split = int(payload.get("split_index", int(n * 0.6)))
    atrs = _atr(bars, payload["atr_period"])
    equity = payload["initial_equity"]
    peak = equity
    max_dd = 0.0
    trades = []
    skipped_below_minimum = 0
    direction = payload.get("direction", "long")
    pos = None
    trade_start_index = max(payload["lookback"], payload["atr_period"] + 1, int(payload.get("trade_start_index", 0)))

    def position_pnl(position, exit_price, exit_index):
        base, execution = calculate_execution_pnl(position["entry"], exit_price, position["side"], position,
                                                payload["fee_bps"], payload["slippage_bps"],
                                                payload.get("market_context") or {},
                                                bars[position["entry_index"]]["timestamp"],
                                                bars[exit_index]["timestamp"], payload.get("market", "unknown"))
        holding = calculate_market_cashflows(
            payload.get("market", "unknown"), position["side"], position.get("quantity"),
            position.get("contract_multiplier"), position.get("quote_to_account_rate"),
            bars[position["entry_index"]]["timestamp"], bars[exit_index]["timestamp"],
            payload.get("market_context") or {},
        )
        return base + holding["cashflow"], holding, execution

    for i in range(max(payload["lookback"], payload["atr_period"] + 1), n):
        b = bars[i]
        closed_this_bar = False
        if pos:
            if pos["side"] == 1:
                stop_hit = b["low"] <= pos["stop"]
                target_hit = b["high"] >= pos["target"]
                stop_fill = min(b["open"], pos["stop"]) if stop_hit else pos["stop"]
            else:
                stop_hit = b["high"] >= pos["stop"]
                target_hit = b["low"] <= pos["target"]
                stop_fill = max(b["open"], pos["stop"]) if stop_hit else pos["stop"]
            if stop_hit or target_hit:
                # Conservative: stop wins when stop and target touch in the same candle.
                exit_price = stop_fill if stop_hit else pos["target"]
                pnl, holding, execution = position_pnl(pos, exit_price, i)
                equity += pnl
                trades.append({
                    "entry_index": pos["entry_index"], "exit_index": i,
                    "side": "long" if pos["side"] == 1 else "short",
                    "pnl": round(pnl, 4), "r": round(pnl / pos["risk_cash"], 4),
                    "quantity": round(pos["quantity"], 8) if pos.get("quantity") is not None else None,
                    "sizing_mode": pos["sizing_mode"],
                    "holding_cashflow": holding["cashflow"],
                    "holding_cashflow_events": holding["events_applied"],
                    "cashflow_warnings": holding["warnings"],
                    "execution_costs": execution,
                    "split": "in_sample" if pos["entry_index"] < split else "out_of_sample",
                })
                peak = max(peak, equity)
                max_dd = max(max_dd, (peak - equity) / peak if peak else 0)
                pos = None
                closed_this_bar = True

        if pos is None and not closed_this_bar and i >= trade_start_index and atrs[i] and i < n - 1:
            window = bars[i-payload["lookback"]:i]
            prior_high = max(x["high"] for x in window)
            prior_low = min(x["low"] for x in window)
            long_signal = b["close"] > prior_high
            short_signal = b["close"] < prior_low
            side = 0
            if direction in ("long", "both") and long_signal:
                side = 1
            elif direction in ("short", "both") and short_signal:
                side = -1

            if side:
                entry = bars[i+1]["open"]
                distance = atrs[i] * payload["stop_atr"]
                if distance > 0 and isfinite(entry):
                    if side == 1:
                        stop, target = entry - distance, entry + distance * payload["reward_risk"]
                    else:
                        stop, target = entry + distance, entry - distance * payload["reward_risk"]
                    sizing = build_sizing(equity, payload["risk_fraction"], distance,
                                           payload.get("market_context") or {})
                    if sizing["can_trade"]:
                        pos = {
                            "entry": entry, "stop": stop, "target": target, "side": side,
                            **sizing, "entry_index": i+1,
                        }
                    else:
                        skipped_below_minimum += 1

        # Include open-position liquidation value in drawdown tracking at each bar close.
        # A signal generated at bar i is not marked before its next-bar entry at i+1.
        if pos and pos["entry_index"] <= i:
            unrealized, _, _ = position_pnl(pos, b["close"], i)
            marked_equity = equity + unrealized
            peak = max(peak, marked_equity)
            max_dd = max(max_dd, (peak - marked_equity) / peak if peak else 0)

    # Open positions are marked to last close but excluded from closed-trade statistics.
    if pos:
        close = bars[-1]["close"]
        pnl, holding, execution = position_pnl(pos, close, n - 1)
        trades.append({
            "entry_index": pos["entry_index"], "exit_index": n-1,
            "side": "long" if pos["side"] == 1 else "short",
            "pnl": round(pnl, 4), "r": round(pnl / pos["risk_cash"], 4),
            "quantity": round(pos["quantity"], 8) if pos.get("quantity") is not None else None,
            "sizing_mode": pos["sizing_mode"],
            "holding_cashflow": holding["cashflow"],
            "holding_cashflow_events": holding["events_applied"],
            "cashflow_warnings": holding["warnings"],
            "split": "in_sample" if pos["entry_index"] < split else "out_of_sample",
            "open_at_end": True,
        })
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak-equity)/peak if peak else 0)

    closed = [t for t in trades if not t.get("open_at_end")]
    wins = [t for t in closed if t["pnl"] > 0]
    losses = [t for t in closed if t["pnl"] < 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))

    def summarize(group):
        group_wins = [t for t in group if t["pnl"] > 0]
        group_losses = [t for t in group if t["pnl"] < 0]
        gw = sum(t["pnl"] for t in group_wins)
        gl = abs(sum(t["pnl"] for t in group_losses))
        return {
            "closed_trades": len(group),
            "win_rate": round(len(group_wins) / len(group), 4) if group else None,
            "profit_factor": round(gw / gl, 4) if gl else (None if not gw else "infinite"),
            "net_pnl": round(sum(t["pnl"] for t in group), 2),
            "expectancy_r": round(sum(t["r"] for t in group) / len(group), 4) if group else None,
        }

    in_sample = summarize([t for t in closed if t["split"] == "in_sample"])
    out_of_sample = summarize([t for t in closed if t["split"] == "out_of_sample"])
    metrics = {
        "direction": direction,
        "sizing_mode": trades[0]["sizing_mode"] if trades else "not_applied",
        "comparison_grade_ready": bool(trades) and all(t.get("sizing_mode") == "contract_aware" for t in trades),
        "total_trades": len(trades), "closed_trades": len(closed),
        "skipped_below_minimum_quantity": skipped_below_minimum,
        "win_rate": round(len(wins)/len(closed), 4) if closed else None,
        "profit_factor": round(gross_win/gross_loss, 4) if gross_loss else (None if not gross_win else "infinite"),
        "net_pnl": round(equity-payload["initial_equity"], 2),
        "return_pct": round((equity/payload["initial_equity"]-1)*100, 4),
        "max_drawdown_pct": round(max_dd*100, 4),
        "drawdown_method": "bar_close_mark_to_market",
        "expectancy_r": round(sum(t["r"] for t in closed)/len(closed), 4) if closed else None,
        "in_sample": in_sample, "out_of_sample": out_of_sample,
        "in_sample_trades": sum(t["split"] == "in_sample" for t in trades),
        "out_of_sample_trades": sum(t["split"] == "out_of_sample" for t in trades),
        "validation": "insufficient_sample" if len(closed) < 30 or out_of_sample["closed_trades"] < 10 else "needs_review",
        "assumptions": [
            f"{direction} breakout", "next-bar-open entry",
            "stop-first if stop and target touch same candle; adverse stop gaps fill at candle open",
            "fixed risk cash per entry", "fee and slippage charged at entry and exit",
            "drawdown includes open-position liquidation value at each bar close",
            "open end-of-data position marked to market; excluded from win-rate and profit-factor",
        ],
    }
    cost_models = {}
    for trade in trades:
        model = (trade.get("execution_costs") or {}).get("model", "missing")
        cost_models[model] = cost_models.get(model, 0) + 1
    metrics["execution_cost_models"] = cost_models
    metrics["provider_cost_coverage_complete"] = bool(trades) and all(
        (trade.get("execution_costs") or {}).get("model", "") == "provider_supplied_historical_two_sided"
        for trade in trades
    )
    metrics["execution_cost_fallback_trades"] = cost_models.get("legacy_bps_fallback", 0)
    return {"metrics": metrics, "trades": trades}
