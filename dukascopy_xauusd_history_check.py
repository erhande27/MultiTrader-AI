"""Compare Dukascopy XAUUSD H4 history with BiQuote's read-only H4 bars.

This is a data-source validation only. It never sends trading commands.
"""
import csv
import math
import sys
from datetime import datetime, timedelta, timezone

import biquote_readonly

MIN_OVERLAP_BARS = 100
CANDLE_DURATION = timedelta(hours=4)


def parse_utc(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def load_dukascopy_csv(path, now=None):
    now = now or datetime.now(timezone.utc)
    candles = {}
    with open(path, newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        required = {"timestamp", "open", "high", "low", "close"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("Dukascopy CSV is missing required OHLC columns")

        for row in reader:
            timestamp = datetime.fromtimestamp(
                int(row["timestamp"]) / 1000, tz=timezone.utc
            )
            # Exclude the still-forming 4-hour candle.
            if timestamp + CANDLE_DURATION > now:
                continue

            values = [float(row[name]) for name in ("open", "high", "low", "close")]
            if not all(math.isfinite(value) and value > 0 for value in values):
                raise ValueError("Invalid Dukascopy OHLC value")
            opening, high, low, closing = values
            if low > min(opening, closing) or high < max(opening, closing) or low > high:
                raise ValueError("Invalid Dukascopy OHLC range")
            if timestamp in candles:
                raise ValueError("Duplicate Dukascopy candle timestamp")
            candles[timestamp] = closing
    return candles


def compare_closes(dukascopy, biquote_bars):
    biquote = {}
    for bar in biquote_readonly.closed_ohlc_bars({"bars": biquote_bars}):
        timestamp = parse_utc(bar["openTime"])
        biquote[timestamp] = float(bar["close"])

    common = sorted(set(dukascopy).intersection(biquote))
    differences = [abs(dukascopy[stamp] - biquote[stamp]) for stamp in common]
    if not differences:
        return {"overlap": 0, "mean_abs_diff": None, "max_abs_diff": None}
    return {
        "overlap": len(common),
        "first": common[0].isoformat(),
        "latest": common[-1].isoformat(),
        "mean_abs_diff": sum(differences) / len(differences),
        "max_abs_diff": max(differences),
    }


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python dukascopy_xauusd_history_check.py <csv-path>")

    dukascopy = load_dukascopy_csv(sys.argv[1])
    payload = biquote_readonly.get_json(biquote_readonly.OHLC_PATH)
    result = compare_closes(dukascopy, payload.get("bars", []))

    print("DUKASCOPY / BIQUOTE XAUUSD H4 HISTORY CHECK")
    print("Mode: READ ONLY - NO ORDERS")
    print("Dukascopy closed H4 candles:", len(dukascopy))
    print("BiQuote closed H4 candles:", len(biquote_readonly.closed_ohlc_bars(payload)))
    print("Common closed candle timestamps:", result["overlap"])
    if result["overlap"]:
        print("First common candle:", result["first"])
        print("Latest common candle:", result["latest"])
        print("Mean absolute close difference (USD):", round(result["mean_abs_diff"], 4))
        print("Maximum absolute close difference (USD):", round(result["max_abs_diff"], 4))

    if result["overlap"] < MIN_OVERLAP_BARS:
        raise SystemExit(
            f"Insufficient overlap: need at least {MIN_OVERLAP_BARS} common closed candles"
        )

    print("History overlap check: PASS")
    print("Price differences are diagnostic only; no strategy integration is enabled.")


if __name__ == "__main__":
    main()
