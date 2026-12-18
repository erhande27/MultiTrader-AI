import inspect
import unittest

from config import CONFIG
from portfolio_backtester import run


class PreventiveStopDefaultTests(unittest.TestCase):
    def test_experimental_preventive_stop_is_disabled_by_default(self):
        self.assertFalse(CONFIG.use_preventive_stop)
        self.assertFalse(inspect.signature(run).parameters["use_preventive_stop"].default)


if __name__ == "__main__":
    unittest.main()
