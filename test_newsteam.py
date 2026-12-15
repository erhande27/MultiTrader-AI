import unittest
from email.utils import formatdate
from datetime import datetime, timezone
from unittest.mock import patch
from dataclasses import replace

import broker
import news
import newsteam
from test_bot import NOW, rising

CFG = replace(newsteam.CFG, strategy="ema", timeframe_seconds=3600,
              symbols=(("yahoo", "X"),), stop_file="yok-boyle-dosya")
BAD = ["Exchange hacked", "Fraud probe", "Lawsuit filed"]


class Tests(unittest.TestCase):
    def run_cycle(self, state, titles, rows=None, now=NOW, general=()):
        rows = rows or rising()
        with patch("bot.sniper_guard.review", return_value={"approved": True}):
            with patch("bot.opportunity_hunter.review",
                       return_value={"approved": True, "score": 80}):
                with patch("bot.capital_guardian.review",
                           return_value={"approved": True, "risk_amount": 2.0}):
                    return newsteam.cycle(
                        state, lambda m, s: rows,
                        (list(general), 3, {"X": titles}), now, CFG)

    def test_analyst_needs_two_distinct(self):
        self.assertEqual(newsteam.analyze(["hack", "hack"])["mood"], "NOTR")
        self.assertEqual(newsteam.analyze(BAD)["mood"], "OLUMSUZ")
        self.assertEqual(newsteam.analyze(["Shares surge", "Analyst upgrade"])["mood"], "OLUMLU")
        self.assertEqual(newsteam.analyze(None)["mood"], "YOK")
        self.assertGreater(newsteam.analyze(BAD)["confidence"], 0)

    def test_news_parser_supports_atom_deduplicates_and_rejects_stale(self):
        recent = datetime.fromtimestamp(NOW - 60, timezone.utc).isoformat().replace("+00:00", "Z")
        stale = formatdate(NOW - news.MAX_AGE - 60, usegmt=True)
        xml = f"""<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>Market update</title><updated>{recent}</updated></entry>
          <entry><title> market UPDATE </title><updated>{recent}</updated></entry>
          <entry><title>Old headline</title><updated>{stale}</updated></entry>
        </feed>"""
        self.assertEqual(news.parse(xml, NOW), ["Market update"])

    def test_rss_minus_zero_timestamp_is_utc(self):
        published = formatdate(NOW - 60)
        xml = f"<rss><channel><item><title>Market crash</title><pubDate>{published}</pubDate></item></channel></rss>"
        self.assertEqual(news.parse(xml, NOW), ["Market crash"])

    def test_market_data_view_uses_stock_session_resampling(self):
        rows = rising(20)
        cfg = replace(CFG, timeframe_seconds=14400)
        with patch("newsteam.market_data.resample", return_value=[]) as resample:
            result = newsteam.market_data_view(
                {"AAPL": rows}, cfg, {"AAPL": "stock"})
        self.assertEqual(result, {"AAPL": []})
        resample.assert_called_once_with(rows, 14400, "stock")

    def test_market_analyst_reports_uptrend(self):
        report = newsteam.analyze_market(rising(260))
        self.assertEqual(report["regime"], "YUKARI")
        self.assertGreaterEqual(report["volatility_pct"], 0)
        self.assertIn("momentum_pct", report)

    def test_collect_reads_symbol_and_macro_feeds(self):
        recent = formatdate(NOW - 60, usegmt=True)
        xml = f"<rss><channel><item><title>Market crash warning</title><pubDate>{recent}</pubDate></item></channel></rss>"
        def symbol_feed(symbol):
            return xml
        def general_feed(url):
            return xml
        general, sources, per_symbol = newsteam.collect(["X", "Y"], NOW, symbol_feed, general_feed)
        self.assertEqual(sources, len(newsteam.GENERAL_FEEDS))
        self.assertEqual(set(per_symbol), {"X", "Y"})
        self.assertTrue(general)

    def test_budget(self):
        self.assertEqual(newsteam.budget([], 3), ("NORMAL", 1.0))
        self.assertEqual(newsteam.budget([], 0)[1], 0.5)
        self.assertEqual(newsteam.budget(["market crash", "bank collapse", "invasion"], 3)[1], 0)

    def test_macro_alarm_does_not_count_case_variants_as_distinct_events(self):
        self.assertEqual(
            newsteam.budget(
                ["Market crash", "market CRASH", "MARKET CRASH"], 3),
            ("DIKKAT", 0.5))
        self.assertEqual(
            newsteam.analyze(["Exchange hacked", "exchange HACKED"])["mood"],
            "NOTR")

    def test_buys_and_halves_size_on_caution(self):
        a, b = broker.new_state(CFG), broker.new_state(CFG)
        self.assertTrue(self.run_cycle(a, [])[0])
        self.run_cycle(b, [], general=["Financial crisis fears"])
        self.assertLess(b["positions"]["X"]["qty"], a["positions"]["X"]["qty"])

    def test_bad_news_blocks_buy(self):
        s = broker.new_state(CFG)
        events, rejected, _ = self.run_cycle(s, BAD)
        self.assertEqual((events, s["positions"]), ([], {}))
        self.assertTrue(rejected)

    def test_alarm_needs_news_and_price(self):
        s = broker.new_state(CFG)
        self.run_cycle(s, [])
        self.run_cycle(s, BAD, now=NOW + 60)
        self.assertIn("X", s["positions"])
        p = s["positions"]["X"]
        price = p["entry"] - 0.7 * (p["entry"] - p["stop"])
        rows = rising()
        t, o, h, low, c = rows[-1]
        dipped = rows[:-1] + [(t, o, h, min(low, price), price)]
        self.run_cycle(s, [], dipped, NOW + 90)
        self.assertIn("X", s["positions"])
        events = self.run_cycle(s, BAD, dipped, NOW + 120)[0]
        self.assertIn("HABER_ALARMI", events[0])
        self.assertEqual(s["positions"], {})


if __name__ == "__main__":
    unittest.main()
