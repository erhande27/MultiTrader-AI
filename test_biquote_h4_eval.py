import unittest
from dataclasses import replace
from unittest.mock import patch

import backtester
from config import CONFIG, for_market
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

    def test_evaluate_document_blocks_unapproved_source_even_with_enough_bars(self):
        document = self.make_document(280)
        report = evaluator.evaluate_document(document)
        self.assertEqual(report["status"], "SOURCE_AUTHORIZATION_REQUIRED")
        self.assertEqual(report["source_authorization"]["missing_authorizations"], ["BiQuote"])
        self.assertFalse(report["backtest_executed"])
        self.assertFalse(report["orders_sent"])

    def test_evaluate_document_requires_permission_for_each_mixed_source(self):
        document = self.make_document(280)
        document["bars"][0]["source"] = "Dukascopy bid/ask midpoint"
        document["source_authorizations"] = {
            "BiQuote": {"status": "approved", "authorization_reference": "terms-ref"}
        }
        report = evaluator.evaluate_document(document)
        self.assertEqual(report["status"], "SOURCE_AUTHORIZATION_REQUIRED")
        self.assertEqual(report["source_authorization"]["missing_authorizations"], ["Dukascopy bid/ask midpoint"])

    def test_evaluate_document_runs_only_with_explicit_source_permission(self):
        document = self.make_document(220)
        document["source_authorizations"] = {
            "BiQuote": {"status": "approved", "authorization_reference": "written-provider-permission"}
        }
        report = evaluator.evaluate_document(document)
        self.assertEqual(report["status"], "INSUFFICIENT_OUT_OF_SAMPLE")
        self.assertFalse(report["orders_sent"])

    def test_below_220_keeps_strategy_gate_closed(self):
        report = evaluator.walk_forward(evaluator.candles_from_document(self.make_document(219)))
        self.assertEqual(report["status"], "NOT_READY")
        self.assertEqual(report["additional_bars"], 1)

    def test_220_ready_but_no_out_of_sample_claim(self):
        report = evaluator.walk_forward(evaluator.candles_from_document(self.make_document(220)))
        self.assertEqual(report["status"], "INSUFFICIENT_OUT_OF_SAMPLE")
        self.assertEqual(report["additional_bars"], 60)

    def test_evaluator_ignores_weekend_flat_placeholder(self):
        doc = self.make_document(0)
        doc["bars"].append({
            "openTime": "2026-11-07T08:00:00Z",
            "open": 4070, "high": 4070, "low": 4070, "close": 4070,
        })
        self.assertEqual(evaluator.candles_from_document(doc), [])

    def test_duplicate_timestamp_is_rejected(self):
        doc = self.make_document(220)
        doc["bars"].append(dict(doc["bars"][-1]))
        with self.assertRaises(ValueError):
            evaluator.candles_from_document(doc)

    def test_open_or_not_yet_closed_candle_is_rejected(self):
        doc = self.make_document(220)
        doc["bars"][-1]["openTime"] = datetime.now(timezone.utc).replace(
            minute=0, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
        with self.assertRaises(ValueError):
            evaluator.candles_from_document(doc)

    def test_walk_forward_uses_agreed_25_atr_stop(self):
        candles = evaluator.candles_from_document(self.make_document(280))
        with patch.object(backtester, "run", return_value={"son_bakiye": 1001.0} ) as mocked:
            evaluator.walk_forward(candles)
        self.assertEqual(mocked.call_count, 3)
        for call in mocked.call_args_list:
            self.assertEqual(call.kwargs["cfg"].atr_stop, 2.5)

    def test_full_team_backtest_applies_forvet_and_defans(self):
        candles = [(float(i * 14400), 2000.0, 2001.0, 1999.0, 2000.0)
                   for i in range(221)]
        cfg = replace(for_market(CONFIG, "gold"), strategy="breakout",
                      atr_stop=2.5, reward_ratio=2.0, starting_capital=1000.0)
        with patch("backtester.strategy.analyze", return_value={"action": "BUY", "atr": 1.0, "score": 1.0}), patch("backtester.sniper_guard.review", return_value={"approved": True}), patch("backtester.guards.critic", return_value=None), patch("backtester.opportunity_hunter.review", return_value={"approved": True}), patch("backtester.capital_guardian.review", return_value={"approved": True}):
            result = backtester.run("XAUUSD", candles, cfg=cfg, start=220,
                                    market="gold", full_team=True)
        self.assertEqual(result["islem"], 1)


if __name__ == "__main__":
    unittest.main()
