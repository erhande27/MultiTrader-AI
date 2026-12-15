import unittest

import research


class WalkForwardRiskRewardTests(unittest.TestCase):
    @staticmethod
    def fold(result, trades=3, drawdown=1.0):
        return {
            "getiri": result,
            "islem": trades,
            "en_buyuk_dusus_%": drawdown,
        }

    def test_grid_contains_distinct_predeclared_profiles(self):
        self.assertEqual(len(research.RISK_REWARD_GRID), 6)
        self.assertEqual(len(set(research.RISK_REWARD_GRID)), 6)

    def test_accepts_two_positive_folds_and_penalizes_one_loser(self):
        results = [
            self.fold(2.0, drawdown=1.0),
            self.fold(1.0, drawdown=1.5),
            self.fold(-0.2, drawdown=2.0),
        ]
        self.assertTrue(research._robust_score(results) > float("-inf"))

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


if __name__ == "__main__":
    unittest.main()
