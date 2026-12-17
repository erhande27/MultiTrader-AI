import unittest
import strategy
import sniper_guard
from dataclasses import replace
from config import CONFIG

def candles_from_closes(closes, start=0, spread=0.2):
    rows=[]
    previous=closes[0]
    for i, close in enumerate(closes):
        opening=previous
        rows.append((start+i*3600, opening, max(opening,close)+spread,
                     min(opening,close)-spread, close))
        previous=close
    return rows

class StrategyFamilyTests(unittest.TestCase):
    def test_mean_reversion_is_distinct_and_triggers_on_oversold_pullback(self):
        closes=[100+i*0.10 for i in range(240)]
        closes += [closes[-1]-i*0.10 for i in range(1,9)]
        rows=candles_from_closes(closes, spread=0.05)
        signal=strategy.analyze(rows, "mean_reversion")
        self.assertEqual(signal["action"], "BUY")
        self.assertGreater(signal["atr"], 0)
        self.assertGreater(signal["score"], 0)

    def test_mean_reversion_exits_at_mean_recovery(self):
        closes=[100+i*0.10 for i in range(240)]
        closes += [closes[-1]-i*0.10 for i in range(1,9)]
        rows=candles_from_closes(closes, spread=0.05)
        # Move back to/above the rolling mean.
        closes += [closes[-1]+i*0.25 for i in range(1,15)]
        rows=candles_from_closes(closes, start=0, spread=0.05)
        self.assertEqual(strategy.analyze(rows, "mean_reversion")["action"], "SELL")

    def test_volatility_expansion_requires_range_expansion_and_prior_high_break(self):
        closes=[100.0]*240
        rows=candles_from_closes(closes, spread=0.05)
        previous=rows[-1][4]
        rows.append((240*3600, previous, previous+2.0, previous-0.1, previous+1.8))
        signal=strategy.analyze(rows, "volatility_expansion")
        self.assertEqual(signal["action"], "BUY")

    def test_volatility_expansion_does_not_buy_without_range_expansion(self):
        closes=[100.0+i*0.01 for i in range(240)]
        rows=candles_from_closes(closes, spread=0.05)
        signal=strategy.analyze(rows, "volatility_expansion")
        self.assertNotEqual(signal["action"], "BUY")

    def test_mean_reversion_guard_uses_strategy_specific_confirmation(self):
        closes=[100+i*0.10 for i in range(240)]
        closes += [closes[-1]-i*0.10 for i in range(1,9)]
        rows=candles_from_closes(closes, spread=0.05)
        signal=strategy.analyze(rows, "mean_reversion")
        cfg=replace(CONFIG, strategy="mean_reversion")
        result=sniper_guard.review(rows, "stock", cfg, signal)
        self.assertTrue(result["approved"], result)

if __name__ == "__main__":
    unittest.main()
