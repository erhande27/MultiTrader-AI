import unittest
from datetime import datetime, timezone, timedelta

import biquote_h4_eval as evaluator


class BiQuoteH4EvaluationTests(unittest.TestCase):
    def make_document(self, count):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        bars = []
        for index in range(count):
            stamp = start + timedelta(hours=4 * index)
            price = 2000 + index
            bars.append({
                "openTime": stamp.isoformat().replace("+00:00", "Z"),
                "open": price, "high": price + 2, "low": price - 2, "close": price + 1,
            })
        return {"symbol": "XAUUSD", "interval": "4h", "provider": "BiQuote",
                "price_basis": "mid", "bars": bars}

    def test_below_220_keeps_strategy_gate_closed(self):
        report = evaluator.walk_forward(evaluator.candles_from_document(self.make_document(219)))
        self.assertEqual(report["status"], "NOT_READY")
        self.assertEqual(report["additional_bars"], 1)

    def test_220_ready_but_no_out_of_sample_claim(self):
        report = evaluator.walk_forward(evaluator.candles_from_document(self.make_document(220)))
        self.assertEqual(report["status"], "INSUFFICIENT_OUT_OF_SAMPLE")
        self.assertEqual(report["additional_bars"], 60)

    def test_duplicate_timestamp_is_rejected(self):
        doc = self.make_document(220)
        doc["bars"].append(dict(doc["bars"][-1]))
        with self.assertRaises(ValueError):
            evaluator.candles_from_document(doc)

    def test_open_or_not_yet_closed_candle_is_rejected(self):
        doc = self.make_document(220)
        doc["bars"][-1]["openTime"] = datetime.now(timezone.utc).replace(
            minute=0, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
        # A timestamp not on an H4 boundary is rejected by alignment validation.
        with self.assertRaises(ValueError):
            evaluator.candles_from_document(doc)


if __name__ == "__main__":
    unittest.main()
