import unittest

import paper
from config import CONFIG


class PaperStrategyConfigTests(unittest.TestCase):
    def test_scheduled_paper_bot_matches_agreed_gold_strategy(self):
        self.assertEqual(paper.CFG.strategy, "breakout")
        self.assertEqual(paper.CFG.timeframe_seconds, 14400)
        self.assertEqual(paper.CFG.atr_stop, 2.5)
        self.assertEqual(paper.CFG.reward_ratio, 2.0)
        self.assertEqual(paper.CFG.symbols, CONFIG.symbols)


if __name__ == "__main__":
    unittest.main()
