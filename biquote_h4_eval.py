"""BiQuote XAUUSD H4 walk-forward evaluation. Read-only; never sends orders."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import replace

import backtester
from config import CONFIG, for_market
from biquote_collect_h4 import DEFAULT_PATH, MIN_REQUIRED, normalize_closed_bars

WINDOWS = 3
MIN_OOS_BARS_PER_WINDOW = 20
MIN_EVALUATION_BARS = MIN_REQUIRED + WINDOWS * MIN_OOS_BARS_PER_WINDOW
SYMBOL = "XAUUSD"


def candles_from_document(document):
    if not isinstance(document, dict):
        raise ValueError("History document must be an object")
    if (document.get("symbol") != SYMBOL or document.get("interval") != "4h"
            or document.get("provider") not in ("BiQuote", "BiQuote + Dukascopy") or document.get("price_basis") != "mid"):
        raise ValueError("History metadata does not match BiQuote XAUUSD H4 mid prices")
    raw = document.get("bars")
    if not isinstance(raw, list):
        raise ValueError("History document has no bars list")
    eligible_raw = []
    for bar in raw:
        stamp = datetime.fromisoformat(bar["openTime"].replace("Z", "+00:00"))
        values = [float(bar[name]) for name in ("open", "high", "low", "close")]
        if stamp.weekday() in (5, 6) and len(set(values)) == 1:
            continue
        eligible_raw.append(bar)
    normalized = normalize_closed_bars(
        {"symbol": SYMBOL, "bars": eligible_raw},
        now=datetime.now(timezone.utc),
    )
    if len(normalized) != len(eligible_raw):
        raise ValueError("History contains an open candle or duplicate timestamp")
    candles = []
    previous = None
    for bar in normalized:
        stamp = datetime.fromisoformat(bar["openTime"].replace("Z", "+00:00"))
        epoch = stamp.timestamp()
        if int(epoch) % (4 * 60 * 60):
            raise ValueError("H4 candle timestamp is not aligned to a 4-hour boundary")
        if previous is not None and epoch <= previous:
            raise ValueError("H4 candle timestamps are not strictly increasing")
        previous = epoch
        candles.append((epoch, bar["open"], bar["high"], bar["low"], bar["close"]))
    return candles


def load_candles(path=DEFAULT_PATH):
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return candles_from_document(document)


def walk_forward(candles):
    if len(candles) < MIN_REQUIRED:
        return {"status": "NOT_READY", "bars": len(candles),
                "required_history": MIN_REQUIRED, "additional_bars": MIN_REQUIRED - len(candles)}
    oos_total = len(candles) - MIN_REQUIRED
    if oos_total < WINDOWS * MIN_OOS_BARS_PER_WINDOW:
        return {"status": "INSUFFICIENT_OUT_OF_SAMPLE", "bars": len(candles),
                "required_history": MIN_REQUIRED,
                "required_oos_bars": WINDOWS * MIN_OOS_BARS_PER_WINDOW,
                "additional_bars": WINDOWS * MIN_OOS_BARS_PER_WINDOW - oos_total}

    cfg = replace(for_market(CONFIG, "gold"), strategy="breakout",
                  timeframe_seconds=4 * 60 * 60, starting_capital=1000.0,
                  atr_stop=2.5, reward_ratio=2.0)
    # Divide every available out-of-sample candle across the three windows.
    # No recent history is silently left unused.
    base_size, remainder = divmod(oos_total, WINDOWS)
    windows = []
    start = MIN_REQUIRED
    for number in range(WINDOWS):
        size = base_size + (1 if number < remainder else 0)
        end = start + size
        result = backtester.run(SYMBOL, candles[:end], cfg=cfg, start=start, market="gold", full_team=True)
        windows.append({
            "window": number + 1,
            "test_bars": size,
            "start": datetime.fromtimestamp(candles[start][0], timezone.utc).isoformat(),
            "end": datetime.fromtimestamp(candles[end - 1][0], timezone.utc).isoformat(),
            **result,
        })
        start = end
    positive = sum(item["son_bakiye"] > cfg.starting_capital for item in windows)
    return {
        "status": "EVALUATED_PAPER_ONLY",
        "symbol": SYMBOL,
        "timeframe": "H4",
        "price_basis": "mid (BiQuote + Dukascopy bid/ask midpoint)",
        "total_bars": len(candles),
        "warmup_bars": MIN_REQUIRED,
        "oos_bars_total": oos_total,
        "oos_bars_per_window": [item["test_bars"] for item in windows],
        "starting_capital_usd_per_window": cfg.starting_capital,
        "fee_rate": cfg.fee_rate,
        "slippage_rate": cfg.slippage,
        "positive_windows": positive,
        "windows": windows,
        "orders_sent": False,
    }


def main(path=DEFAULT_PATH):
    report = walk_forward(load_candles(path))
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    summary_path = __import__("os").environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write("## BiQuote XAUUSD H4 walk-forward (paper-only)\n\n")
            handle.write("```json\n" + rendered + "\n```\n")
    if report["status"] == "NOT_READY":
        print("Strategy gate remains CLOSED; no demo order.")
    elif report["status"] == "INSUFFICIENT_OUT_OF_SAMPLE":
        print("At least 3 x 20 out-of-sample bars are required; no performance claim.")
    return report


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH)
