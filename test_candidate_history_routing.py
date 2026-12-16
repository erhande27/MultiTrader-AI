import unittest
from unittest.mock import patch

from portfolio_backtester import _review_pre_entry


class CandidateHistoryRoutingTests(unittest.TestCase):
    def test_pre_entry_guard_receives_the_selected_symbols_history(self):
        history_a = [(i, 100, 101, 99, 100) for i in range(450)]
        history_b = [(i, 200, 201, 199, 200) for i in range(450)]

        with patch("portfolio_backtester.pre_entry_guard.review",
                   return_value={"approved": True}) as review:
            _review_pre_entry({"A": history_a, "B": history_b}, "B")

        passed_history = review.call_args.args[0]
        self.assertEqual(passed_history, history_b[-400:])
        self.assertNotEqual(passed_history, history_a[-400:])


if __name__ == "__main__":
    unittest.main()
