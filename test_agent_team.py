import unittest
from unittest.mock import patch
from dataclasses import replace

import broker
import risk_manager
from agents import capital_guardian, opportunity_hunter
from config import CONFIG


class AgentTeamTests(unittest.TestCase):
    def setUp(self):
        self.cfg = replace(CONFIG, stop_file="NO_STOP_FILE")

    def test_defense_approves_risk_within_budget(self):
        state = broker.new_state(self.cfg)
        result = capital_guardian.review(state, 1000.0, 100.0, 98.0, self.cfg)
        self.assertTrue(result["approved"])
        self.assertLessEqual(result["risk_amount"], 5.0)

    def test_defense_rejects_daily_loss_limit(self):
        state = broker.new_state(self.cfg)
        risk_manager.update_limits(state, 1000.0, "day")
        risk_manager.update_limits(state, 975.0, "day")
        result = capital_guardian.review(state, 975.0, 100.0, 98.0, self.cfg)
        self.assertFalse(result["approved"])
        self.assertIn("Gunluk", result["reason"])

    def test_defense_rejects_invalid_stop(self):
        state = broker.new_state(self.cfg)
        result = capital_guardian.review(state, 1000.0, 100.0, 101.0, self.cfg)
        self.assertFalse(result["approved"])

    def test_offense_rejects_non_buy_signal(self):
        result = opportunity_hunter.review([], {"action": "HOLD"}, self.cfg)
        self.assertFalse(result["approved"])
        self.assertIn("mum", result["reason"])

    def test_offense_approves_valid_setup(self):
        candles = [(i, 100, 102, 99, 101) for i in range(230)]
        with patch("agents.opportunity_hunter.strategy.ema", side_effect=[110.0, 105.0, 100.0]), \
             patch("agents.opportunity_hunter.strategy.rsi", return_value=60.0):
            result = opportunity_hunter.review(
                candles, {"action": "BUY", "atr": 2.0, "score": 1.0}, self.cfg)
        self.assertTrue(result["approved"])
        self.assertGreater(result["score"], 0)

    def test_offense_rejects_insufficient_reward_ratio(self):
        candles = [(i, 100, 102, 99, 101) for i in range(230)]
        with patch("agents.opportunity_hunter.strategy.ema", side_effect=[110.0, 105.0, 100.0]), \
             patch("agents.opportunity_hunter.strategy.rsi", return_value=60.0):
            result = opportunity_hunter.review(
                candles,
                {"action": "BUY", "atr": 2.0, "score": 1.0},
                replace(self.cfg, reward_ratio=1.0),
            )
        self.assertFalse(result["approved"])
        self.assertIn("risk/getiri", result["reason"])


if __name__ == "__main__":
    unittest.main()
