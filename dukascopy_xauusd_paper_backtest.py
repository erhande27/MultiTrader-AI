"""Run the current paper.py strategy on Dukascopy XAUUSD H1 data.

This is a historical paper simulation only. It does not connect to a broker
or submit orders. Dukascopy candles are bid-based; costs remain assumptions
from config.py until the demo broker's exact fee and spread are verified.
"""
import sys
from datetime import datetime, timezone

import research
from dukascopy_xauusd_h1_check import load_h1_csv, aggregate_closed_h4


def load_hourly(path, now=None):
    """Convert validated UTC H1 candles to market_data's epoch-seconds format."""
    parsed = load_h1_csv(path, now=now)
    return [(int(stamp.timestamp()), opening, high, low, close)
            for stamp, opening, high, low, close in parsed]


def configure_research():
    """Compare a small, predeclared strategy/timeframe/stop grid on XAUUSD."""
    # Validate the exact intended setup; do not mix in other strategies,
    # timeframes, or stop distances in this run.
    research.CANDIDATE_STRATEGIES = ("breakout",)
    research.TIMEFRAMES = (14400,)
    research.RISK_REWARD_GRID = ((2.5, 2.0),)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python dukascopy_xauusd_paper_backtest.py <csv-path>")

    hourly = load_hourly(sys.argv[1])
    utc_rows = [
        (datetime.fromtimestamp(row[0], timezone.utc),
         row[1], row[2], row[3], row[4])
        for row in hourly
    ]
    h4 = aggregate_closed_h4(utc_rows)
    print("DUKASCOPY XAUUSD HISTORICAL PAPER BACKTEST")
    print("Mode: READ ONLY DATA / PAPER SIMULATION / NO ORDERS")
    print("Price basis: Dukascopy BID candles")
    print("Closed H1 candles:", len(hourly))
    print("Complete H4 candles:", len(h4))
    print("Required H4 warm-up:", 220)
    if len(h4) < 220:
        raise SystemExit("Insufficient H4 history; no strategy evaluation performed")

    # Compare alternatives without changing live or paper execution settings.
    configure_research()
    print("Candidate strategy: breakout")
    print("Candidate timeframe: H4 (4 hours)")
    print("Candidate risk profile: 2.5 ATR stop / 2.0R target")
    print("Costs: assumptions from config.py; not verified broker costs")
    print()
    report = research.report({"XAUUSD": ("gold", hourly)})
    print(report)


if __name__ == "__main__":
    main()
