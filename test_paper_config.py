"""Ensure the paper runner cannot drift from the canonical tested setup."""
import unittest

import paper
from config import CONFIG


class PaperConfigurationTests(unittest.TestCase):
    def test_paper_uses_canonical_strategy_timeframe_and_risk(self):
        self.assertEqual(paper.CFG.strategy, CONFIG.strategy)
        self.assertEqual(paper.CFG.timeframe_seconds, CONFIG.timeframe_seconds)
        self.assertEqual(paper.CFG.atr_stop, CONFIG.atr_stop)
        self.assertEqual(paper.CFG.reward_ratio, CONFIG.reward_ratio)

    def test_paper_only_changes_its_persistent_state_file(self):
        self.assertEqual(paper.CFG.state_file, "paper_state.json")
        for field in ("starting_capital", "risk_per_trade", "max_daily_loss",
                      "max_total_drawdown", "max_open_positions",
                      "max_position_fraction", "fee_rate", "slippage",
                      "strategy", "timeframe_seconds", "atr_stop",
                      "reward_ratio", "symbols"):
            self.assertEqual(getattr(paper.CFG, field), getattr(CONFIG, field), field)


if __name__ == "__main__":
    unittest.main()
