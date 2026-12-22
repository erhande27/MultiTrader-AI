import unittest

import paper


class PaperStrategyConfigTests(unittest.TestCase):
    def test_scheduled_paper_bot_matches_agreed_gold_strategy(self):
        self.assertEqual(paper.CFG.strategy, "hull")
        self.assertEqual(paper.CFG.timeframe_seconds, 86400)
        self.assertEqual(paper.CFG.atr_stop, 1.5)
        self.assertEqual(paper.CFG.reward_ratio, 3.0)
        self.assertTrue(paper.CFG.long_only)
        self.assertIn(("bist", "XU030.IS"), paper.CFG.symbols)


if __name__ == "__main__":
    unittest.main()
