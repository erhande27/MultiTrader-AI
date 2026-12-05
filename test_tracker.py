import unittest
from datetime import date, timedelta

import tracker


def rows(count, step):
    first = date(2026, 12, 5) - timedelta(days=299)
    return [((first + timedelta(i)).isoformat(), 100 * step ** i) for i in range(count)]


class Tests(unittest.TestCase):
    def test_nothing_before_start(self):
        r = tracker.replay(rows(300, 1.001), 100)
        self.assertEqual((r["bot"], r["hold"], r["trades"]), (100, 100, 0))

    def test_uptrend_buys_once(self):
        r = tracker.replay(rows(340, 1.001), 100)
        self.assertEqual(r["trades"], 1)
        self.assertAlmostEqual(r["bot"], r["hold"])
        self.assertGreater(r["bot"], 103)

    def test_downtrend_stays_cash(self):
        r = tracker.replay(rows(340, 0.999), 100)
        self.assertEqual(r["bot"], 100)
        self.assertLess(r["hold"], 97)

    def test_report(self):
        self.assertAlmostEqual(sum(tracker.WEIGHTS.values()), 1)
        self.assertIn("1000.00", tracker.report({s: rows(300, 1.001) for s in tracker.WEIGHTS}))


if __name__ == "__main__":
    unittest.main()
