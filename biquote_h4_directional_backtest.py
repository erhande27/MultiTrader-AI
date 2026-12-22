"""Direction-separated XAUUSD H4 paper backtest. Read-only; never sends orders."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
import strategy
from biquote_h4_eval import load_candles

STARTING_CAPITAL = 1000.0
RISK_FRACTION = 0.005
MAX_NOTIONAL_FRACTION = 0.25
ATR_STOP = 2.5
REWARD_R = 2.0
FEE_RATE = 0.0005
SLIPPAGE = 0.0005
WARMUP = 220

def _fill(price, side, entry):
    return price * (1 + SLIPPAGE if (side == 1) == entry else 1 - SLIPPAGE)

def simulate_direction(candles, direction):
    if direction not in ("BUY", "SELL"):
        raise ValueError("direction must be BUY or SELL")
    side = 1 if direction == "BUY" else -1
    equity, peak, max_dd = STARTING_CAPITAL, STARTING_CAPITAL, 0.0
    trades, i = [], WARMUP
    while i < len(candles) - 1:
        signal = strategy.analyze(candles[:i], "breakout")
        if signal["action"] != direction or signal["atr"] <= 0:
            i += 1
            continue
        entry_bar = candles[i]
        entry = _fill(entry_bar[1], side, True)
        distance = ATR_STOP * signal["atr"]
        stop = entry - side * distance
        target = entry + side * REWARD_R * distance
        risk_per_unit = distance + (entry + abs(stop)) * FEE_RATE
        qty = min((equity * RISK_FRACTION) / risk_per_unit,
                  (equity * MAX_NOTIONAL_FRACTION) / entry)
        if qty <= 0:
            i += 1
            continue
        entry_fee = qty * entry * FEE_RATE
        exit_price, reason, exit_index = None, None, i
        for j in range(i, len(candles)):
            opening, high, low = candles[j][1:4]
            if side == 1:
                if low <= stop:
                    exit_price, reason = min(opening, stop), "STOP"
                elif high >= target:
                    exit_price, reason = max(opening, target), "TARGET"
            else:
                if high >= stop:
                    exit_price, reason = max(opening, stop), "STOP"
                elif low <= target:
                    exit_price, reason = min(opening, target), "TARGET"
            if reason:
                exit_index = j
                break
        if exit_price is None:
            exit_index = len(candles) - 1
            exit_price, reason = candles[exit_index][4], "DATA_END"
        exit_fill = _fill(exit_price, side, False)
        exit_fee = qty * exit_fill * FEE_RATE
        pnl = qty * side * (exit_fill - entry) - entry_fee - exit_fee
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak if peak else 0.0)
        trades.append({
            "entry_time": datetime.fromtimestamp(entry_bar[0], timezone.utc).isoformat(),
            "exit_time": datetime.fromtimestamp(candles[exit_index][0], timezone.utc).isoformat(),
            "entry": round(entry, 4), "exit": round(exit_fill, 4),
            "qty": round(qty, 6), "pnl_usd": round(pnl, 2), "reason": reason,
        })
        i = exit_index + 1
    wins = sum(t["pnl_usd"] > 0 for t in trades)
    gross_profit = sum(t["pnl_usd"] for t in trades if t["pnl_usd"] > 0)
    gross_loss = -sum(t["pnl_usd"] for t in trades if t["pnl_usd"] < 0)
    return {
        "direction": direction, "trades": len(trades), "wins": wins,
        "losses": len(trades) - wins,
        "win_rate_pct": round(100 * wins / len(trades), 1) if trades else 0.0,
        "net_pnl_usd": round(equity - STARTING_CAPITAL, 2),
        "ending_equity_usd": round(equity, 2),
        "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else None,
        "max_drawdown_pct": round(max_dd * 100, 2), "trades_detail": trades,
    }

def run(path=None):
    candles = load_candles(Path(path)) if path else load_candles()
    if len(candles) <= WARMUP:
        return {"status": "NOT_READY", "bars": len(candles),
                "required": WARMUP + 1, "orders_sent": False}
    return {
        "status": "PAPER_BACKTEST_ONLY", "symbol": "XAUUSD", "timeframe": "H4",
        "bars": len(candles), "warmup_bars": WARMUP, "oos_bars": len(candles) - WARMUP,
        "assumptions": {
            "starting_equity_usd_each": STARTING_CAPITAL,
            "risk_per_trade_pct": RISK_FRACTION * 100,
            "max_notional_pct": MAX_NOTIONAL_FRACTION * 100,
            "stop_atr": ATR_STOP, "target_r": REWARD_R,
            "fee_rate_each_side_pct": FEE_RATE * 100,
            "slippage_each_side_pct": SLIPPAGE * 100,
            "entry": "next H4 candle open after closed-candle signal",
            "same_candle_stop_and_target": "stop first (conservative)",
        },
        "BUY": simulate_direction(candles, "BUY"),
        "SELL": simulate_direction(candles, "SELL"),
        "orders_sent": False,
    }

if __name__ == "__main__":
    report = run(sys.argv[1] if len(sys.argv) > 1 else None)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    summary = __import__("os").environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("## BUY vs SELL directional backtest (paper-only)\\n\\n")
            handle.write(rendered + "\\n")
