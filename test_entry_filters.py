import unittest

import strategy


def rising_history():
    rows = []
    for i in range(240):
        # Gentle bullish drift with alternating pullbacks: RSI stays below
        # the exhaustion ceiling while EMA50 remains above EMA200.
        close = 100.0 + i * 0.006 + (0.05 if i % 2 else 0.0)
        rows.append((i * 3600, close, close + 0.1, close - 0.1, close))
    return rows


class BreakoutEntryQualityTests(unittest.TestCase):
    def test_reasonable_breakout_extension_is_allowed(self):
        rows = rising_history()
        level = max(c[2] for c in rows[-48:])
        close = level + 0.1
        rows.append((240 * 3600, close - 0.02, close + 0.05,
                     close - 0.05, close))
        result = strategy.analyze(rows, "breakout")
        self.assertEqual(result["action"], "BUY")

    def test_late_overextended_breakout_is_rejected(self):
        rows = rising_history()
        close = 102.0
        rows.append((240 * 3600, close - 0.02, close + 0.05,
                     close - 0.05, close))
        result = strategy.analyze(rows, "breakout")
        self.assertEqual(result["action"], "HOLD")


if __name__ == "__main__":
    unittest.main()
