import unittest
from dataclasses import replace
from unittest.mock import patch

import research
from config import CONFIG


class WalkForwardRiskRewardTests(unittest.TestCase):
    def test_portfolio_data_uses_one_calendar_cut_for_symbols_with_different_history_starts(self):
        # Both symbols cover the same overlap, but one history starts 100 hours later.
        first = [(i * 3600, 100.0, 101.0, 99.0, 100.5) for i in range(500)]
        second = [((i + 100) * 3600, 200.0, 201.0, 199.0, 200.5) for i in range(500)]
        data = {"EARLY": ("crypto", first), "LATE": ("stock", second)}
        prepared, starts = research.portfolio_data(data, 3600, "test")
        self.assertEqual(set(prepared), {"EARLY", "LATE"})
        early_test_start = prepared["EARLY"][1][starts["EARLY"]][0]
        late_test_start = prepared["LATE"][1][starts["LATE"]][0]
        self.assertEqual(early_test_start, late_test_start)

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

    def test_rejection_diagnostics_explain_negative_median(self):
        results = [self.fold(1.0), self.fold(0.0), self.fold(-0.1)]
        reason = research._rejection_reason(results)
        self.assertIn("zararli pencere sayisi fazla (2/3)", reason)
        self.assertIn("medyan getiri sifir veya negatif", reason)

    def test_rejection_diagnostics_explain_losing_folds(self):
        results = [self.fold(2.0), self.fold(-0.1), self.fold(-0.2)]
        reason = research._rejection_reason(results)
        self.assertIn("zararli pencere sayisi fazla (2/3)", reason)
        self.assertIn("medyan getiri sifir veya negatif", reason)

    def test_rejection_diagnostics_explain_risk_adjusted_score(self):
        results = [self.fold(-0.12, drawdown=0.49), self.fold(1.99, drawdown=1.36),
                   self.fold(4.82, drawdown=1.31)]
        self.assertIn("risk-duzeltilmis puan sifir/negatif",
                      research._rejection_reason(results))

    def test_rejection_diagnostics_explain_insufficient_trades(self):
        results = [self.fold(1.0, trades=1), self.fold(2.0, trades=1),
                   self.fold(3.0, trades=0)]
        self.assertEqual(research._rejection_reason(results), "yetersiz islem (2/3)")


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


if __name__ == "__main__":
    unittest.main()
