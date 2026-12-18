"""Validate Dukascopy XAUUSD H1 history and build complete closed H4 candles."""
import csv
import math
import sys
from datetime import datetime, timedelta, timezone

H1 = timedelta(hours=1)
H4 = timedelta(hours=4)
MIN_H4_BARS = 220


def load_h1_csv(path, now=None):
    now = now or datetime.now(timezone.utc)
    rows = {}
    with open(path, newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        required = {"timestamp", "open", "high", "low", "close"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("Dukascopy CSV is missing required OHLC columns")
        for row in reader:
            stamp = datetime.fromtimestamp(int(row["timestamp"]) / 1000, tz=timezone.utc)
            if stamp + H1 > now:
                continue
            values = [float(row[k]) for k in ("open", "high", "low", "close")]
            if not all(math.isfinite(v) and v > 0 for v in values):
                raise ValueError("Invalid H1 OHLC value")
            o, h, l, c = values
            if l > min(o, c) or h < max(o, c) or l > h:
                raise ValueError("Invalid H1 OHLC range")
            if stamp in rows:
                raise ValueError("Duplicate H1 timestamp")
            rows[stamp] = (stamp, o, h, l, c)
    return [rows[t] for t in sorted(rows)]


def aggregate_closed_h4(hourly):
    """Aggregate only UTC-aligned groups containing all four consecutive H1 bars."""
    by_time = {row[0]: row for row in hourly}
    starts = sorted({row[0].replace(hour=(row[0].hour // 4) * 4, minute=0,
                                    second=0, microsecond=0) for row in hourly})
    out = []
    for start in starts:
        expected = [start + H1 * i for i in range(4)]
        group = [by_time.get(t) for t in expected]
        if any(row is None for row in group):
            continue
        out.append((start, group[0][1], max(r[2] for r in group),
                    min(r[3] for r in group), group[-1][4]))
    return out


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python dukascopy_xauusd_h1_check.py <csv-path>")
    hourly = load_h1_csv(sys.argv[1])
    h4 = aggregate_closed_h4(hourly)
    print("DUKASCOPY XAUUSD H1 -> H4 HISTORY CHECK")
    print("Mode: READ ONLY - NO ORDERS")
    print("Closed H1 candles:", len(hourly))
    print("Complete closed H4 candles:", len(h4))
    if h4:
        print("First H4:", h4[0][0].isoformat())
        print("Latest H4:", h4[-1][0].isoformat())
    print("Required closed H4 candles:", MIN_H4_BARS)
    if len(h4) < MIN_H4_BARS:
        raise SystemExit("Insufficient complete H4 history; strategy remains disabled")
    print("H1 history sufficiency: PASS")
    print("This check does not enable or submit trades.")


if __name__ == "__main__":
    main()
