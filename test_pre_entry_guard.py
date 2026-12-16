import unittest

from pre_entry_guard import review


def rising(count=40):
    return [(i, 100 + i, 101 + i, 99 + i, 100 + i) for i in range(count)]


class PreEntryGuardTests(unittest.TestCase):
    def test_requires_completed_history(self):
        result = review(rising(20))
        self.assertFalse(result["approved"])
        self.assertIn("yeterli", result["reason"])

    def test_allows_orderly_rising_market(self):
        result = review(rising())
        self.assertTrue(result["approved"])

    def test_blocks_bearish_impulse_before_entry(self):
        candles = rising()
        t = candles[-1][0] + 1
        candles.append((t, 140.0, 141.0, 130.0, 131.0))
        result = review(candles)
        self.assertFalse(result["approved"])
        self.assertIn("SERT_SATICILI_MUM", result["signals"])

    def test_does_not_modify_candles(self):
        candles = rising()
        original = list(candles)
        review(candles)
        self.assertEqual(candles, original)


if __name__ == "__main__":
    unittest.main()
