import unittest
from dataclasses import replace
from unittest.mock import patch

import research
from config import CONFIG


class WalkForwardRiskRewardTests(unittest.TestCase):
    @staticmethod
    def fold(result, trades=3, drawdown=1.0):
        return {
            "getiri": result,
            "islem": trades,
            "en_buyuk_dusus_%": drawdown,
        }

    def test_validation_preserves_live_total_drawdown_limit(self):
        cfg = replace(CONFIG, max_total_drawdown=0.03)
        with patch("research._training_folds", return_value=[({}, {})]), \
             patch("research.portfolio_backtester.run", return_value={"getiri": 0.0}) as run:
            research.validate_candidate({}, "breakout", 14400, cfg, 1.5, 2.0)
        self.assertEqual(run.call_args.args[1].max_total_drawdown, 0.03)

    def test_holdout_preserves_live_total_drawdown_limit(self):
        cfg = replace(CONFIG, max_total_drawdown=0.04)
        with patch("research.portfolio_data", return_value=({"X": ("stock", [])}, {"X": 0})), \
             patch("research.portfolio_backtester.run", return_value={"son_bakiye": 1000}) as run:
            research.evaluate_portfolio({}, "breakout", 14400, "test", cfg, 1.5, 2.0)
        self.assertEqual(run.call_args.args[1].max_total_drawdown, 0.04)


    def test_portfolio_split_uses_one_shared_calendar_cutoff(self):
        start_a = 1_700_000_000
        start_b = start_a + 24 * 3600
        rows_a = [(start_a + i * 3600, 100, 101, 99, 100) for i in range(600)]
        rows_b = [(start_b + i * 3600, 200, 201, 199, 200) for i in range(600)]
        data = {"A": ("stock", rows_a), "B": ("forex", rows_b)}

        cutoff = research._common_cut_time(data)
        expected = int(start_b + (rows_a[-1][0] - start_b) * research.TRAIN)
        self.assertEqual(cutoff, expected)

        with patch("research.market_data.resample", side_effect=lambda rows, seconds: rows):
            train, _ = research.portfolio_data(data, 3600, "train")
            test, starts = research.portfolio_data(data, 3600, "test")

        # Each symbol's training section ends before the same cutoff; test
        # candles begin after it, with the crossing candle excluded.
        for symbol in ("A", "B"):
            train_rows = train[symbol][1]
            test_rows = test[symbol][1][starts[symbol]:]
            self.assertLessEqual(train_rows[-1][0] + 3600, cutoff)
            self.assertGreaterEqual(test_rows[0][0], cutoff)

    def test_common_cut_time_rejects_non_overlapping_history(self):
        rows_a = [(i * 3600, 100, 101, 99, 100) for i in range(500)]
        rows_b = [((i + 1000) * 3600, 100, 101, 99, 100) for i in range(500)]
        self.assertIsNone(research._common_cut_time({
            "A": ("stock", rows_a), "B": ("forex", rows_b)
        }))

    def test_grid_contains_distinct_predeclared_profiles(self):
        self.assertEqual(len(research.RISK_REWARD_GRID), 6)
        self.assertEqual(len(set(research.RISK_REWARD_GRID)), 6)

    def test_accepts_only_positive_robustness_score(self):
        results = [
            self.fold(3.0, drawdown=0.5),
            self.fold(2.0, drawdown=0.5),
            self.fold(-0.1, drawdown=0.5),
        ]
        self.assertGreater(research._robust_score(results), 0.0)

    def test_rejects_candidate_when_robustness_score_is_negative(self):
        # This matches the previously selected candidate: +1.99% median,
        # 1.36% worst drawdown and one losing fold => score -0.19.
        results = [
            self.fold(-0.12, drawdown=0.49),
            self.fold(1.99, drawdown=1.36),
            self.fold(4.82, drawdown=1.31),
        ]
        self.assertEqual(research._robust_score(results), float("-inf"))

    def test_rejects_two_losing_folds(self):
        results = [
            self.fold(2.0),
            self.fold(-0.1),
            self.fold(-0.2),
        ]
        self.assertEqual(research._robust_score(results), float("-inf"))

    def test_rejects_non_positive_median(self):
        results = [self.fold(1.0), self.fold(0.0), self.fold(-0.1)]
        self.assertEqual(research._robust_score(results), float("-inf"))

    def test_rejects_too_few_trades(self):
        results = [self.fold(1.0, trades=1), self.fold(2.0, trades=1), self.fold(3.0, trades=0)]
        self.assertEqual(research._robust_score(results), float("-inf"))


    def test_trade_diagnostics_identifies_worst_trade_and_exit_reason(self):
        trades = [
            {"symbol": "BTC-USD", "reason": "STOP", "pnl": -12.5},
            {"symbol": "AAPL", "reason": "KAR_AL", "pnl": 4.0},
            {"symbol": "ETH-USD", "reason": "STOP", "pnl": -8.0},
        ]
        lines = research._trade_diagnostics(trades, limit=2)
        report = "\\n".join(lines)
        self.assertIn("BTC-USD | STOP | -12.50 USD", report)
        self.assertIn("STOP: 2 islem | -20.50 USD", report)
        self.assertIn("AAPL | KAR_AL | +4.00 USD", report)

    def test_trade_diagnostics_reports_symbol_stats_and_stop_gaps(self):
        trades = [
            {"symbol": "AAPL", "reason": "STOP", "pnl": -10.0,
             "stop_gap_pct": 3.5, "realized_r": -2.1},
            {"symbol": "AAPL", "reason": "KAR_AL", "pnl": 8.0,
             "stop_gap_pct": 0.0, "realized_r": 1.8},
            {"symbol": "BTC-USD", "reason": "STOP", "pnl": -4.0,
             "stop_gap_pct": 0.0, "realized_r": -1.0},
        ]
        lines = research._trade_diagnostics(trades)
        report = "\\n".join(lines)
        self.assertIn("AAPL: 1/2 kazanan (%50.0) | -2.00 USD", report)
        self.assertIn("Stop seviyesinin altinda acilis kaynakli kayip: 1 islem | -10.00 USD", report)
        self.assertIn("stop asimi %3.50", report)


    def test_fold_quality_reports_win_rate_profit_factor_and_expectancy(self):
        result = {
            "islemler": [
                {"pnl": 4.0},
                {"pnl": 6.0},
                {"pnl": -5.0},
                {"pnl": -1.0},
            ]
        }
        quality = research._fold_quality(result)
        self.assertEqual(quality["trades"], 4)
        self.assertEqual(quality["win_rate"], 50.0)
        self.assertEqual(quality["profit_factor"], 10.0 / 6.0)
        self.assertEqual(quality["expectancy"], 1.0)

    def test_fold_quality_handles_no_closed_trades(self):
        quality = research._fold_quality({})
        self.assertEqual(quality["trades"], 0)
        self.assertEqual(quality["win_rate"], 0.0)
        self.assertEqual(quality["profit_factor"], 0.0)
        self.assertEqual(quality["expectancy"], 0.0)


if __name__ == "__main__":
    unittest.main()
