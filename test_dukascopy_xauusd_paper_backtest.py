import csv
import os
import tempfile
import unittest
from datetime import datetime, timezone

from dukascopy_xauusd_paper_backtest import configure_research, load_hourly
import research


class DukascopyPaperBacktestInputTests(unittest.TestCase):
    def test_research_grid_compares_distinct_strategies_and_timeframes(self):
        original = (
            research.CANDIDATE_STRATEGIES,
            research.TIMEFRAMES,
            research.RISK_REWARD_GRID,
        )
        try:
            configure_research()
            self.assertEqual(research.CANDIDATE_STRATEGIES, ("ema", "trend", "breakout"))
            self.assertEqual(research.TIMEFRAMES, (3600, 14400))
            self.assertEqual(research.RISK_REWARD_GRID, ((1.5, 2.0), (2.0, 2.0)))
        finally:
            (research.CANDIDATE_STRATEGIES,
             research.TIMEFRAMES,
             research.RISK_REWARD_GRID) = original

    def test_loads_closed_h1_as_epoch_seconds_and_excludes_open_bar(self):
        rows = [
            (0, 100.0, 102.0, 99.0, 101.0),
            (3600000, 101.0, 103.0, 100.0, 102.0),
            (7200000, 102.0, 104.0, 101.0, 103.0),
            (10800000, 103.0, 105.0, 102.0, 104.0),
            (14400000, 104.0, 106.0, 103.0, 105.0),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "xauusd.csv")
            with open(path, "w", newline="", encoding="utf-8") as target:
                writer = csv.writer(target)
                writer.writerow(["timestamp", "open", "high", "low", "close"])
                writer.writerows(rows)
            loaded = load_hourly(
                path, now=datetime.fromtimestamp(5 * 3600 - 1, timezone.utc)
            )
        self.assertEqual(len(loaded), 4)
        self.assertEqual(loaded[0], (0, 100.0, 102.0, 99.0, 101.0))
        self.assertEqual(loaded[-1][0], 3 * 3600)


if __name__ == "__main__":
    unittest.main()
