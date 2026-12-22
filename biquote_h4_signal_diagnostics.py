"""Explain why BiQuote XAUUSD H4 breakout signals are absent; read-only. No orders."""
from collections import Counter
from datetime import datetime, timezone
import json
import sys
from pathlib import Path

import strategy
from biquote_h4_eval import load_candles


def diagnose(candles, start=220, end=None):
    end = len(candles) if end is None else min(end, len(candles))
    counts = Counter()
    samples = []
    for i in range(start, end):
        history = candles[max(0, i - strategy.WINDOW):i]
        if len(history) < 220:
            counts["insufficient_history"] += 1
            continue
        window = history[-strategy.WINDOW:]
        closes = [c[4] for c in window]
        close = closes[-1]
        volatility = strategy.atr(window)
        ema200 = strategy.ema(closes, 200)
        ema50 = strategy.ema(closes, 50)
        strength = strategy.rsi(closes)
        prior = window[-(strategy.BREAKOUT_LOOKBACK + 1):-1]
        high = max(c[2] for c in prior)
        low = min(c[3] for c in prior)
        bull = close > ema200 and ema50 > ema200
        bear = close < ema200 and ema50 < ema200
        buy_rsi = 50 < strength < 80
        sell_rsi = 20 < strength < 50
        buy_break = close > high
        sell_break = close < low
        up_ext = (close - high) / volatility if volatility > 0 else 0
        down_ext = (low - close) / volatility if volatility > 0 else 0
        buy_extension = 0 < up_ext <= strategy.MAX_BREAKOUT_EXTENSION_ATR
        sell_extension = 0 < down_ext <= strategy.MAX_BREAKOUT_EXTENSION_ATR
        counts["evaluated_bars"] += 1
        counts["bullish_regime"] += int(bull)
        counts["bearish_regime"] += int(bear)
        counts["buy_rsi_pass"] += int(buy_rsi)
        counts["sell_rsi_pass"] += int(sell_rsi)
        counts["buy_breakout_pass"] += int(buy_break)
        counts["sell_breakout_pass"] += int(sell_break)
        counts["buy_extension_pass"] += int(buy_extension)
        counts["sell_extension_pass"] += int(sell_extension)
        signal = strategy.analyze(history, "breakout")["action"]
        counts["BUY_signals"] += int(signal == "BUY")
        counts["SELL_signals"] += int(signal == "SELL")
        counts["HOLD_signals"] += int(signal == "HOLD")
        if signal != "HOLD":
            samples.append({
                "time": datetime.fromtimestamp(candles[i][0], timezone.utc).isoformat(),
                "signal": signal, "close": close, "rsi": round(strength, 2),
                "ema50": round(ema50, 2), "ema200": round(ema200, 2),
                "breakout_high": round(high, 2), "breakout_low": round(low, 2),
                "extension_atr": round(up_ext if signal == "BUY" else down_ext, 3),
            })
    return {"bars": end - start, "counts": dict(counts), "signal_examples": samples[:10]}


def main(path):
    candles = load_candles(path) if path else load_candles()
    print(json.dumps(diagnose(candles), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
