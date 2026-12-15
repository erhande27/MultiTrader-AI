import unittest
from dataclasses import replace
from email.utils import formatdate
from unittest.mock import patch

import broker
import guards
import news
import paper
from test_bot import NOW, rising


def feed(*titles, when=NOW - 100):
    items = "".join(f"<item><title>{t}</title><pubDate>{formatdate(when)}</pubDate></item>" for t in titles)
    return f"<rss><channel>{items}</channel></rss>"


class Tests(unittest.TestCase):
    cfg = replace(paper.CFG, strategy="ema", timeframe_seconds=3600,
                  symbols=(("yahoo", "X"),), stop_file="yok-boyle-dosya")

    def approved_guards(self):
        return (
            patch("bot.sniper_guard.review", return_value={"approved": True}),
            patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}),
            patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}),
        )

    def test_loss_streak_pause(self):
        s = broker.new_state()
        s["trades"] = [{"pnl": -1, "closed": NOW, "opened": 0}] * 3
        self.assertIn("mola", guards.discipline(s, NOW + 60))
        self.assertIsNone(guards.discipline(s, NOW + 90000))

    def test_daily_entry_limit(self):
        s = broker.new_state()
        s["trades"] = [{"pnl": 1, "closed": NOW, "opened": NOW}] * 3
        self.assertIsNotNone(guards.discipline(s, NOW))

    def test_critic(self):
        self.assertIsNotNone(guards.critic("yahoo", 100, 0.1, self.cfg))
        self.assertIsNone(guards.critic("yahoo", 3, 3, self.cfg))
        # Tam sinirda kayan nokta yuvarlamasi alimi yanlislikla engellememeli.
        self.assertIsNone(guards.critic("yahoo", 140, 1.4, self.cfg))

    def test_news(self):
        self.assertEqual(news.check("X", NOW, lambda s: feed("Exchange hacked", "Fraud probe"))[0], "OLUMSUZ")
        self.assertEqual(news.check("X", NOW, lambda s: feed("Software award", "Warm outlook"))[0], "OK")
        self.assertEqual(news.check("X", NOW, lambda s: feed("hack", "fraud", when=NOW - 200000))[1], 0)
        self.assertEqual(news.check("X", NOW, lambda s: "bozuk")[0], "YOK")

    def test_bad_news_blocks_buy(self):
        rejected = []
        veto = paper.make_veto(rejected, self.cfg, lambda s, n: ("OLUMSUZ", 2, ["a", "b"]))
        s = broker.new_state(self.cfg)
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            _, events = paper.step(s, lambda m, n: rising(), NOW, self.cfg, veto)
        self.assertEqual((events, s["positions"]), ([], {}))
        self.assertTrue(rejected)

    def test_veto_never_blocks_exit(self):
        rows, s = rising(), broker.new_state(self.cfg)
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            paper.step(s, lambda m, n: rows, NOW, self.cfg)
            self.assertIn("X", s["positions"])
            last = rows[-1][4]
            crash = rows + [(rows[-1][0] + 3600, last, last, last * .8, last * .8)]
            paper.step(s, lambda m, n: crash, NOW + 3600, self.cfg, lambda *a: "engel")
        self.assertEqual(s["positions"], {})


if __name__ == "__main__":
    unittest.main()
