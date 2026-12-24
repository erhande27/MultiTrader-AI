"""Separate prototype engines for trend-following and mean-reversion hypotheses.

Signals are evaluated at candle close and entered at the next candle open.
This is research-grade OHLC simulation, not a full execution simulator.
"""
from math import isfinite
from .backtest import _atr
from .position_sizing import build_sizing, calculate_trade_pnl
from .cashflows import calculate_market_cashflows
from .execution_costs import calculate_execution_pnl

def _ema(values, period):
    out = [None] * len(values)
    if len(values) < period:
        return out
    value = sum(values[:period]) / period
    out[period - 1] = value
    alpha = 2 / (period + 1)
    for i in range(period, len(values)):
        value = values[i] * alpha + value * (1 - alpha)
        out[i] = value
    return out

def _rsi(values, period):
    out = [None] * len(values)
    if len(values) <= period:
        return out
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    def value(gain, loss):
        if loss == 0:
            return 100.0 if gain > 0 else 50.0
        rs = gain / loss
        return 100 - (100 / (1 + rs))
    out[period] = value(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        avg_gain = ((avg_gain * (period - 1)) + gains[i - 1]) / period
        avg_loss = ((avg_loss * (period - 1)) + losses[i - 1]) / period
        out[i] = value(avg_gain, avg_loss)
    return out

def _summary(group):
    wins = [t for t in group if t["pnl"] > 0]
    losses = [t for t in group if t["pnl"] < 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    return {
        "closed_trades": len(group),
        "win_rate": round(len(wins) / len(group), 4) if group else None,
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss else (None if not gross_win else "infinite"),
        "net_pnl": round(sum(t["pnl"] for t in group), 2),
        "expectancy_r": round(sum(t["r"] for t in group) / len(group), 4) if group else None,
    }

def run_strategy_backtest(payload: dict) -> dict:
    family = payload["strategy_family"]
    bars = [b if isinstance(b, dict) else b.model_dump() for b in payload["bars"]]
    closes = [b["close"] for b in bars]
    atrs = _atr(bars, payload["atr_period"])
    if family in ("trend_following", "scalping"):
        fast = _ema(closes, payload["fast_period"])
        slow = _ema(closes, payload["slow_period"])
        warmup = max(payload["slow_period"], payload["atr_period"] + 1)
    elif family == "mean_reversion":
        rsi = _rsi(closes, payload["rsi_period"])
        warmup = max(payload["rsi_period"] + 1, payload["atr_period"] + 1)
    elif family == "momentum":
        momentum = [None] * len(closes)
        period = payload["momentum_period"]
        for index in range(period, len(closes)):
            base = closes[index - period]
            momentum[index] = ((closes[index] / base) - 1) * 100 if base else None
        warmup = max(period + 1, payload["atr_period"] + 1)
    elif family == "order_flow":
        flow_bars = payload["order_flow_bars"]
        imbalance = []
        for flow in flow_bars:
            total = flow["buy_volume"] + flow["sell_volume"]
            imbalance.append((flow["buy_volume"] - flow["sell_volume"]) / total if total > 0 else None)
        warmup = payload["atr_period"] + 1
    else:
        raise ValueError("Unsupported strategy family.")

    n = len(bars)
    split = int(payload.get("split_index", int(n * 0.6)))
    equity = payload["initial_equity"]
    peak = equity
    max_dd = 0.0
    trades = []
    skipped_below_minimum = 0
    direction = payload.get("direction", "both")
    pos = None
    trade_start_index = max(warmup, int(payload.get("trade_start_index", warmup)))

    def position_pnl(position, exit_price, exit_index):
        base, execution = calculate_execution_pnl(position["entry"], exit_price, position["side"], position,
                                                payload["fee_bps"], payload["slippage_bps"],
                                                payload.get("market_context") or {},
                                                bars[position["entry_index"]]["timestamp"],
                                                bars[exit_index]["timestamp"], payload["market"])
        holding = calculate_market_cashflows(
            payload["market"], position["side"], position.get("quantity"),
            position.get("contract_multiplier"), position.get("quote_to_account_rate"),
            bars[position["entry_index"]]["timestamp"], bars[exit_index]["timestamp"],
            payload.get("market_context") or {},
        )
        return base + holding["cashflow"], holding, execution

    def finish(position, exit_price, index, reason):
        nonlocal equity, peak, max_dd, pos
        pnl, holding, execution = position_pnl(position, exit_price, index)
        equity += pnl
        trades.append({
            "entry_index": position["entry_index"], "exit_index": index,
            "side": "long" if position["side"] == 1 else "short",
            "pnl": round(pnl, 4), "r": round(pnl / position["risk_cash"], 4),
            "quantity": round(position["quantity"], 8) if position.get("quantity") is not None else None,
            "sizing_mode": position["sizing_mode"],
            "holding_cashflow": holding["cashflow"],
            "holding_cashflow_events": holding["events_applied"],
            "cashflow_warnings": holding["warnings"],
            "execution_costs": execution,
            "split": "in_sample" if position["entry_index"] < split else "out_of_sample",
            "exit_reason": reason,
        })
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak if peak else 0)
        pos = None

    for i in range(warmup, n - 1):
        b = bars[i]
        closed_this_bar = False
        long_signal = short_signal = exit_long = exit_short = False
        if family in ("trend_following", "scalping"):
            long_signal = fast[i] is not None and fast[i - 1] is not None and fast[i] > slow[i] and fast[i - 1] <= slow[i - 1]
            short_signal = fast[i] is not None and fast[i - 1] is not None and fast[i] < slow[i] and fast[i - 1] >= slow[i - 1]
            exit_long, exit_short = short_signal, long_signal
        elif family == "mean_reversion":
            current_rsi = rsi[i]
            if current_rsi is not None:
                long_signal = current_rsi <= payload["oversold"]
                short_signal = current_rsi >= payload["overbought"]
                exit_long = current_rsi >= 50
                exit_short = current_rsi <= 50
        elif family == "momentum":
            current_momentum = momentum[i]
            if current_momentum is not None:
                threshold = payload["momentum_threshold_pct"]
                long_signal = current_momentum >= threshold
                short_signal = current_momentum <= -threshold
                exit_long = current_momentum <= 0
                exit_short = current_momentum >= 0
        else:
            current_imbalance = imbalance[i]
            if current_imbalance is not None:
                threshold = payload["order_flow_imbalance_threshold"]
                long_signal = current_imbalance >= threshold
                short_signal = current_imbalance <= -threshold
                exit_long = current_imbalance <= 0
                exit_short = current_imbalance >= 0

        if pos:
            if pos["side"] == 1:
                stop_hit, target_hit = b["low"] <= pos["stop"], b["high"] >= pos["target"]
                stop_fill = min(b["open"], pos["stop"]) if stop_hit else pos["stop"]
            else:
                stop_hit, target_hit = b["high"] >= pos["stop"], b["low"] <= pos["target"]
                stop_fill = max(b["open"], pos["stop"]) if stop_hit else pos["stop"]
            if stop_hit or target_hit:
                # Conservative same-candle rule: stop takes priority over target.
                fill = stop_fill if stop_hit else pos["target"]
                finish(pos, fill, i, "stop" if stop_hit else "target")
                closed_this_bar = True
            elif (pos["side"] == 1 and exit_long) or (pos["side"] == -1 and exit_short):
                finish(pos, b["close"], i, "signal_exit")
                closed_this_bar = True
            elif family == "scalping" and i - pos["entry_index"] >= payload["scalp_max_holding_bars"]:
                finish(pos, b["close"], i, "time_exit")
                closed_this_bar = True

        if pos is None and not closed_this_bar and i >= trade_start_index and atrs[i] and isfinite(bars[i + 1]["open"]):
            side = 0
            if direction in ("long", "both") and long_signal:
                side = 1
            elif direction in ("short", "both") and short_signal:
                side = -1
            if side:
                entry = bars[i + 1]["open"]
                distance = atrs[i] * payload["stop_atr"]
                if distance > 0:
                    stop = entry - distance if side == 1 else entry + distance
                    target = entry + distance * payload["reward_risk"] if side == 1 else entry - distance * payload["reward_risk"]
                    sizing = build_sizing(equity, payload["risk_fraction"], distance,
                                           payload.get("market_context") or {})
                    if sizing["can_trade"]:
                        pos = {
                            "entry": entry, "stop": stop, "target": target, "side": side,
                            **sizing, "entry_index": i + 1,
                        }
                    else:
                        skipped_below_minimum += 1

        # Track liquidation-value drawdown while positions remain open.
        # Do not mark a signal before its scheduled next-bar entry.
        if pos and pos["entry_index"] <= i:
            unrealized, _, _ = position_pnl(pos, b["close"], i)
            marked_equity = equity + unrealized
            peak = max(peak, marked_equity)
            max_dd = max(max_dd, (peak - marked_equity) / peak if peak else 0)

    if pos:
        last = bars[-1]["close"]
        pnl, holding, execution = position_pnl(pos, last, n - 1)
        equity += pnl
        trades.append({
            "entry_index": pos["entry_index"], "exit_index": n - 1,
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
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak if peak else 0)

    closed = [t for t in trades if not t.get("open_at_end")]
    in_sample = _summary([t for t in closed if t["split"] == "in_sample"])
    out_of_sample = _summary([t for t in closed if t["split"] == "out_of_sample"])
    wins = [t for t in closed if t["pnl"] > 0]
    losses = [t for t in closed if t["pnl"] < 0]
    gross_win, gross_loss = sum(t["pnl"] for t in wins), abs(sum(t["pnl"] for t in losses))
    metrics = {
        "strategy_family": family, "direction": direction,
        "sizing_mode": trades[0]["sizing_mode"] if trades else "not_applied",
        "comparison_grade_ready": bool(trades) and all(t.get("sizing_mode") == "contract_aware" for t in trades),
        "comparison_grade_blockers": (["One or more trades use normalized risk units because contract multiplier, conversion rate, quantity step, or minimum quantity is missing."] if any(t.get("sizing_mode") != "contract_aware" for t in trades) else ([] if trades else ["No trades were generated; sizing readiness is unproven."])) ,
        "total_trades": len(trades), "closed_trades": len(closed),
        "skipped_below_minimum_quantity": skipped_below_minimum,
        "win_rate": round(len(wins) / len(closed), 4) if closed else None,
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss else (None if not gross_win else "infinite"),
        "net_pnl": round(equity - payload["initial_equity"], 2),
        "return_pct": round((equity / payload["initial_equity"] - 1) * 100, 4),
        "max_drawdown_pct": round(max_dd * 100, 4),
        "drawdown_method": "bar_close_mark_to_market",
        "expectancy_r": round(sum(t["r"] for t in closed) / len(closed), 4) if closed else None,
        "in_sample": in_sample, "out_of_sample": out_of_sample,
        "assumptions": [
            f"{family} signals calculated at candle close; entries at next candle open",
            "ATR stop and fixed R target; stop takes priority on same-candle stop/target touch",
            "adverse opening gaps fill at the open; target gaps are filled conservatively at target",
            "fees and slippage charged on entry and exit",
            "drawdown includes open-position liquidation value at each bar close; intrabar extremes are not measured",
            "normalized risk-unit sizing is exploratory only and is not comparable across instruments",
            "a position closed on a candle cannot re-enter from that same candle signal",
            "open end-of-data position marked to market and excluded from closed-trade statistics",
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
