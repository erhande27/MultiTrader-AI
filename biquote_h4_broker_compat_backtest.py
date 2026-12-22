"""Broker-compatible XAUUSD H4 paper backtest. READ ONLY: never sends orders."""
import json
import math
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

import strategy
from biquote_h4_eval import load_candles

STARTING_EQUITY = 10_000.0
RISK_FRACTION = 0.005
MIN_VOLUME = 0.01
VOLUME_STEP = 0.01
MAX_VOLUME = 1000.0
CONTRACT_SIZE = 100.0  # XAUUSD: 100 troy ounces per lot (BiQuote config terms)
LEVERAGE = 10.0        # Match the user's BiQuote DEMO account setting
MAX_MARGIN_FRACTION = 0.20
ATR_STOP = 2.5
REWARD_R = 2.0
FEE_RATE_EACH_SIDE = 0.0005
SLIPPAGE_RATE_EACH_SIDE = 0.0005
WARMUP = 220


def floor_volume(volume, step=VOLUME_STEP):
    if not math.isfinite(volume) or volume <= 0 or step <= 0:
        return 0.0
    units = (Decimal(str(volume)) / Decimal(str(step))).to_integral_value(rounding=ROUND_DOWN)
    return float(units * Decimal(str(step)))


def adverse_fill(price, side, is_entry):
    """Apply adverse percentage slippage to entry and exit fills."""
    adverse = SLIPPAGE_RATE_EACH_SIDE
    direction = side if is_entry else -side
    return price * (1 + direction * adverse)


def minimum_lot_stop_risk(entry, stop_distance, side=1):
    """Estimated USD stop loss for BUY (+1) or SELL (-1), including costs."""
    if side not in (-1, 1):
        raise ValueError("side must be +1 (BUY) or -1 (SELL)")
    exit_reference = entry - side * stop_distance
    entry_fill = adverse_fill(entry, side, True)
    exit_fill = adverse_fill(exit_reference, side, False)
    gross = abs(entry_fill - exit_fill) * MIN_VOLUME * CONTRACT_SIZE
    fees = (abs(entry_fill) + abs(exit_fill)) * MIN_VOLUME * CONTRACT_SIZE * FEE_RATE_EACH_SIDE
    return gross + fees


def size_volume(equity, free_margin, entry, stop_distance, side=1):
    """Return (lots, reason, minimum-lot risk, planned risk)."""
    budget = equity * RISK_FRACTION
    min_risk = minimum_lot_stop_risk(entry, stop_distance, side)
    risk_per_lot = min_risk / MIN_VOLUME
    risk_lots = floor_volume(budget / risk_per_lot)
    margin_per_lot = CONTRACT_SIZE * entry / LEVERAGE
    margin_lots = floor_volume((free_margin * MAX_MARGIN_FRACTION) / margin_per_lot)
    volume = min(risk_lots, margin_lots, MAX_VOLUME)
    if volume < MIN_VOLUME:
        return 0.0, "BELOW_MINIMUM_OR_RISK_MARGIN_LIMIT", min_risk, 0.0
    planned = volume * risk_per_lot
    if planned > budget * 1.000001:
        raise RuntimeError("Risk budget exceeded by volume sizing")
    return volume, "OK", min_risk, planned


def simulate_direction(candles, direction):
    if direction not in ("BUY", "SELL"):
        raise ValueError("direction must be BUY or SELL")
    side = 1 if direction == "BUY" else -1
    equity = STARTING_EQUITY
    peak = equity
    max_dd = 0.0
    trades = []
    skipped_min_lot = 0
    skipped_details = []
    i = WARMUP

    while i < len(candles) - 1:
        signal = strategy.analyze(candles[:i], "breakout")
        if signal["action"] != direction or signal["atr"] <= 0:
            i += 1
            continue

        bar = candles[i]
        raw_entry = bar[1]
        entry = adverse_fill(raw_entry, side, True)
        distance = ATR_STOP * signal["atr"]
        stop = entry - side * distance
        target = entry + side * REWARD_R * distance
        # Conservative free-margin model: one position at a time.
        used_margin = 0.0
        free_margin = max(0.0, equity - used_margin)
        volume, sizing_status, min_risk, planned_risk = size_volume(
            equity, free_margin, entry, distance, side=side
        )
        if volume < MIN_VOLUME:
            skipped_min_lot += 1
            skipped_details.append({
                "signal_time": datetime.fromtimestamp(candles[i - 1][0], timezone.utc).isoformat(),
                "entry_time": datetime.fromtimestamp(bar[0], timezone.utc).isoformat(),
                "entry_price": round(entry, 4),
                "atr": round(signal["atr"], 4),
                "stop_distance": round(distance, 4),
                "minimum_lot_stop_risk_usd": round(min_risk, 2),
                "risk_budget_usd": round(equity * RISK_FRACTION, 2),
                "reason": sizing_status,
            })
            i += 1
            continue

        entry_fee = volume * CONTRACT_SIZE * abs(entry) * FEE_RATE_EACH_SIDE
        exit_reference = None
        reason = None
        exit_index = i
        for j in range(i, len(candles)):
            opening, high, low = candles[j][1:4]
            if side == 1:
                if low <= stop:
                    exit_reference, reason = min(opening, stop), "STOP"
                elif high >= target:
                    exit_reference, reason = max(opening, target), "TARGET"
            else:
                if high >= stop:
                    exit_reference, reason = max(opening, stop), "STOP"
                elif low <= target:
                    exit_reference, reason = min(opening, target), "TARGET"
            if reason:
                exit_index = j
                break

        if exit_reference is None:
            exit_index = len(candles) - 1
            exit_reference = candles[exit_index][4]
            reason = "DATA_END"

        exit_fill = adverse_fill(exit_reference, side, False)
        exit_fee = volume * CONTRACT_SIZE * abs(exit_fill) * FEE_RATE_EACH_SIDE
        gross_pnl = volume * CONTRACT_SIZE * side * (exit_fill - entry)
        pnl = gross_pnl - entry_fee - exit_fee
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak if peak > 0 else 0.0)

        trades.append({
            "entry_time": datetime.fromtimestamp(bar[0], timezone.utc).isoformat(),
            "exit_time": datetime.fromtimestamp(candles[exit_index][0], timezone.utc).isoformat(),
            "direction": direction,
            "volume_lots": round(volume, 2),
            "entry": round(entry, 4),
            "exit": round(exit_fill, 4),
            "minimum_lot_stop_risk_usd": round(min_risk, 2),
            "planned_risk_usd": round(planned_risk, 2),
            "gross_pnl_usd": round(gross_pnl, 2),
            "fees_usd": round(entry_fee + exit_fee, 2),
            "net_pnl_usd": round(pnl, 2),
            "exit_reason": reason,
            "sizing_status": sizing_status,
        })
        i = exit_index + 1

    wins = sum(t["net_pnl_usd"] > 0 for t in trades)
    gross_profit = sum(t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] > 0)
    gross_loss = -sum(t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] < 0)
    skipped_risks = [item["minimum_lot_stop_risk_usd"] for item in skipped_details]
    net_pnl = round(equity - STARTING_EQUITY, 2)
    gate_passed = bool(trades) and net_pnl > 0
    return {
        "direction": direction,
        "status": ("PASS" if gate_passed else
                   "NOT_EXECUTABLE_MINIMUM_LOT" if not trades and skipped_min_lot else
                   "NO_VALID_TRADES"),
        "gate_passed": gate_passed,
        "trades": len(trades),
        "skipped_below_minimum": skipped_min_lot,
        "skipped_minimum_lot_risk_usd": {
            "minimum": round(min(skipped_risks), 2) if skipped_risks else None,
            "average": round(sum(skipped_risks) / len(skipped_risks), 2) if skipped_risks else None,
            "maximum": round(max(skipped_risks), 2) if skipped_risks else None,
        },
        "skipped_details": skipped_details,
        "wins": wins,
        "losses": len(trades) - wins,
        "win_rate_pct": round(100 * wins / len(trades), 1) if trades else 0.0,
        "net_pnl_usd": net_pnl,
        "ending_equity_usd": round(equity, 2),
        "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else None,
        "max_drawdown_pct": round(max_dd * 100, 2),
        "trades_detail": trades,
    }


def run(path=None):
    candles = load_candles(Path(path)) if path else load_candles()
    if len(candles) <= WARMUP:
        return {
            "status": "NOT_READY",
            "bars": len(candles),
            "required": WARMUP + 1,
            "orders_sent": False,
        }
    return {
        "status": "MINIMUM_LOT_PAPER_DIAGNOSTIC",
        "gate_passed": False,
        "symbol": "XAUUSD",
        "timeframe": "H4",
        "bars": len(candles),
        "warmup_bars": WARMUP,
        "oos_bars": len(candles) - WARMUP,
        "orders_sent": False,
        "broker_constraints": {
            "minimum_volume_lots": MIN_VOLUME,
            "volume_step_lots": VOLUME_STEP,
            "contract_size_oz_per_lot_assumed": CONTRACT_SIZE,
            "contract_size_verified_with_broker": False,
            "demo_leverage_assumed": LEVERAGE,
            "leverage_verified_with_broker": False,
            "starting_equity_usd": STARTING_EQUITY,
            "risk_per_trade_pct": RISK_FRACTION * 100,
            "max_margin_pct_of_free_margin": MAX_MARGIN_FRACTION * 100,
        },
        "cost_model": {
            "commission_pct_each_side": FEE_RATE_EACH_SIDE * 100,
            "slippage_pct_each_side": SLIPPAGE_RATE_EACH_SIDE * 100,
            "note": "Explicit stress assumptions; BiQuote DEMO simulator itself documents zero commission and zero slippage. These are not claimed as a verified external broker fee schedule.",
        },
        "execution_assumptions": {
            "entry": "next H4 candle open, adverse slippage applied",
            "exit": "stop/target at first observed OHLC touch, gap-aware, adverse slippage applied",
            "same_candle_stop_and_target": "stop first (conservative)",
            "one_position_at_a_time": True,
            "swap_and_variable_spread": "not modelled; must be added if broker schedule/history is supplied",
        },
        "broker_specification_status": "PARTIALLY_UNVERIFIED",
        "broker_specification_note": "Minimum lot and volume step were taken from the user-reported BiQuote constraints. Contract size, margin formula, spread, commission, and swap schedules still require broker confirmation. This is a diagnostic, not a fully verified broker execution model.",
        "BUY": simulate_direction(candles, "BUY"),
        "SELL": simulate_direction(candles, "SELL"),
    }


if __name__ == "__main__":
    report = run(sys.argv[1] if len(sys.argv) > 1 else None)
    report["strategy_gate"] = {
        "passed": bool(report.get("BUY", {}).get("gate_passed")) and bool(report.get("SELL", {}).get("gate_passed")),
        "decision": "CONTINUE_DEMO_ONLY" if (report.get("BUY", {}).get("gate_passed") and report.get("SELL", {}).get("gate_passed")) else "BLOCK_ALL_ORDERS",
        "reason": "Both BUY and SELL must independently execute valid minimum-lot trades and finish net positive after costs. No order is sent by this script.",
    }
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("## BiQuote broker-compatible minimum-lot backtest (paper-only)\n\n")
            handle.write(rendered + "\n")
