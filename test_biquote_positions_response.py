"""Regression tests for BiQuote open-position response shapes."""
import unittest

from biquote_h4_demo_trader import normalize_positions


class NormalizePositionsTests(unittest.TestCase):
    def test_accepts_bare_list(self):
        self.assertEqual(normalize_positions([{"id": 1}, {"id": 2}]), [{"id": 1}, {"id": 2}])

    def test_accepts_wrapped_object(self):
        self.assertEqual(normalize_positions({"positions": [{"id": 7}]}), [{"id": 7}])

    def test_empty_wrapped_object_is_empty(self):
        self.assertEqual(normalize_positions({}), [])

    def test_filters_non_object_entries(self):
        self.assertEqual(normalize_positions([{"id": 1}, None, "bad"]), [{"id": 1}])

    def test_rejects_invalid_shapes(self):
        with self.assertRaises(RuntimeError):
            normalize_positions("bad")
        with self.assertRaises(RuntimeError):
            normalize_positions({"positions": "bad"})


if __name__ == "__main__":
    unittest.main()
