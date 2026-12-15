import os
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import replace

import backtester
import bot
import broker
import guards
import market_data
import portfolio_backtester
import research
import risk_manager
import strategy
import sniper_guard
import trend_sentinel
from config import CONFIG

NOW = 1_750_000_000 // 3600 * 3600 + 10


def rising(count=120):
    rows = []
    price = 100.0
    for i in range(count):
        close = price + (1.0 if i % 3 else -1.0)
        rows.append((NOW - 10 - (count - 1 - i) * 3600, price, max(price, close) + .2, min(price, close) - .2, close))
        price = close
    return rows


class Tests(unittest.TestCase):
    cfg = replace(CONFIG, stop_file="yok-boyle-dosya")

    def test_buy_then_sell(self):
        s = broker.new_state(self.cfg)
        self.assertIsNotNone(broker.buy(s, "X", 100, 1, 1, self.cfg))
        broker.sell(s, "X", 103, "T", 2, self.cfg)
        self.assertEqual(s["positions"], {})
        self.assertAlmostEqual(s["cash"], 1000 + s["trades"][0]["pnl"])

    def test_stop_loss_within_risk(self):
        s = broker.new_state(self.cfg)
        p = broker.buy(s, "X", 100, 1, 1, self.cfg)
        t = broker.sell(s, "X", p["stop"], "STOP", 2, self.cfg)
        self.assertLessEqual(-t["pnl"], 5.0000001)

    def test_limits(self):
        s = broker.new_state(self.cfg)
        for n in "ABCDE":
            broker.buy(s, n, 100, 1, 1, self.cfg)
        self.assertEqual(len(s["positions"]), 3)
        self.assertLessEqual(sum(p["qty"] * p["entry"] for p in s["positions"].values()), 1000)

    def test_daily_and_total_limits(self):
        s = broker.new_state(self.cfg)
        risk_manager.update_limits(s, 1000, "d1")
        risk_manager.update_limits(s, 975, "d1")
        self.assertIsNotNone(risk_manager.block_reason(s, 975))
        risk_manager.update_limits(s, 975, "d2")
        self.assertIsNone(risk_manager.block_reason(s, 975))
        risk_manager.update_limits(s, 949, "d3")
        risk_manager.update_limits(s, 999, "d4")
        self.assertTrue(s["halted"])

    def test_broker_preserves_entry_quality_metadata(self):
        s = broker.new_state(self.cfg)
        metadata = {
            "strategy": "breakout",
            "signal_score": 1.25,
            "rsi": 61.0,
            "sniper_votes": 2,
        }
        broker.buy(s, "X", 100, 1, 1, self.cfg, entry_metadata=metadata)
        trade = broker.sell(s, "X", 103, "TARGET", 2, self.cfg)
        self.assertEqual(trade["entry_metadata"], metadata)

    def test_trade_diagnostics_lists_entry_metrics_per_closed_trade(self):
        trades = [{
            "symbol": "X", "opened": 100, "closed": 200,
            "reason": "STOP", "pnl": -2.0,
            "entry_metadata": {
                "signal_score": 1.75, "rsi": 68.0,
                "ema200_gap_pct": 3.2, "atr_fraction": 0.01,
                "sniper_votes": 2,
            },
        }]
        report = "\\n".join(research._trade_diagnostics(trades))
        self.assertIn("ISLEM BAZINDA GIRIS KALITESI", report)
        self.assertIn("RSI 68.0", report)
        self.assertIn("skor 1.75", report)
        self.assertIn("STOP | -2.00 USD", report)

    def test_gap_and_both_hit(self):
        p = {"stop": 98, "target": 104}
        self.assertEqual(broker.exit_price(p, (0, 95, 96, 94, 95)), (95, "STOP"))
        self.assertEqual(broker.exit_price(p, (0, 100, 105, 97, 100)), (98, "STOP"))

    def test_bot_buys_once_and_stops_out(self):
        rows, s = rising(), broker.new_state(self.cfg)
        self.assertEqual(strategy.analyze(rows[:-1])["action"], "BUY")
        cfg = replace(self.cfg, symbols=(("crypto", "X"),))
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            bot.run_once(s, lambda m, n: rows, NOW, cfg)
            bot.run_once(s, lambda m, n: rows, NOW + 60, cfg)
        self.assertEqual(list(s["positions"]), ["X"])
        self.assertEqual(s["trades"], [])
        last = rows[-1][4]
        crash = rows + [(rows[-1][0] + 3600, last, last, last * .8, last * .8)]
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            bot.run_once(s, lambda m, n: crash, NOW + 3600, cfg)
        self.assertEqual(s["trades"][0]["reason"], "STOP")
        self.assertEqual(s["positions"], {})
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            bot.run_once(s, lambda m, n: crash, NOW + 3660, cfg)
        self.assertEqual(s["positions"], {})

    def test_stale_data_and_stop_file(self):
        cfg = replace(self.cfg, symbols=(("crypto", "X"),))
        s = broker.new_state(cfg)
        bot.run_once(s, lambda m, n: rising(), NOW + 86400, cfg)
        self.assertEqual(s["positions"], {})
        with tempfile.NamedTemporaryFile() as f:
            bot.run_once(s, lambda m, n: rising(), NOW, replace(cfg, stop_file=f.name))
        self.assertEqual(s["positions"], {})

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.json")
            s = broker.new_state()
            broker.buy(s, "X", 100, 1, 1)
            broker.save(s, path)
            self.assertEqual(broker.load(path), s)

    def test_backtest(self):
        for seed in range(20):
            r = backtester.run("X", market_data.demo(seed, 800, NOW))
            self.assertGreater(r["son_bakiye"], 900)
            self.assertLess(r["en_buyuk_dusus_%"], 8)

    def test_resample(self):
        rows = [
            (0, 1, 5, 1, 2), (3600, 2, 9, 2, 3),
            (7200, 3, 6, 2, 4), (10800, 4, 7, 3, 5),
            (14400, 5, 8, 4, 6),
        ]
        self.assertEqual(market_data.resample(rows, 14400),
                         [(0, 1, 9, 1, 5)])

    def test_resample_discards_incomplete_continuous_market_buckets(self):
        rows = [
            (0, 1, 2, 1, 2), (3600, 2, 3, 2, 3),
            (14400, 3, 4, 3, 4), (18000, 4, 5, 4, 5),
            (21600, 5, 6, 5, 6),
        ]
        self.assertEqual(market_data.resample(rows, 14400), [])

    def test_stock_resample_groups_complete_session_hours_and_drops_tail(self):
        rows = [
            (13 * 3600, 10, 11, 9, 10.5),
            (14 * 3600, 10.5, 12, 10, 11.5),
            (15 * 3600, 11.5, 13, 11, 12.5),
            (16 * 3600, 12.5, 14, 12, 13.5),
            (17 * 3600, 13.5, 15, 13, 14.5),
            (18 * 3600, 14.5, 16, 14, 15.5),
            (24 * 3600 + 13 * 3600, 15.5, 17, 15, 16.5),
            (24 * 3600 + 14 * 3600, 16.5, 18, 16, 17.5),
            (24 * 3600 + 15 * 3600, 17.5, 19, 17, 18.5),
            (24 * 3600 + 16 * 3600, 18.5, 20, 18, 19.5),
        ]
        result = market_data.resample(rows, 14400, "stock")
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], (13 * 3600, 10, 14, 9, 13.5))
        self.assertEqual(result[1], (24 * 3600 + 13 * 3600, 15.5, 20, 15, 19.5))

    def test_strategies_and_report(self):
        rows = market_data.demo(1, 2400, NOW)
        for name in strategy.NAMES:
            self.assertIn(strategy.analyze(rows, name)["action"], ("BUY", "SELL", "HOLD"))
        text = research.report({"X": ("forex", rows)})
        self.assertIn("SONUC", text)
        self.assertIn("X", text)

    def test_test_period_not_used_for_selection(self):
        rows = market_data.demo(2, 2400, NOW)
        cut = int(len(rows) * research.TRAIN)
        changed = rows[:cut] + [(r[0], *(x * 3 for x in r[1:])) for r in rows[cut:]]
        pick = lambda d: research.choose({"X": ("stock", d)})[0]
        self.assertEqual(pick(rows), pick(changed))



    def test_shared_portfolio_uses_one_cash_pool(self):
        rows = rising(320)
        data = {"X": ("crypto", rows), "Y": ("crypto", rows)}
        with patch("portfolio_backtester.sniper_guard.review",
                   return_value={"approved": True, "votes": 2,
                                 "voters": ["ema", "trend"],
                                 "strategy_actions": {"ema": "BUY", "trend": "BUY",
                                                      "breakout": "HOLD"}}):
            result = portfolio_backtester.run(data, self.cfg)
        self.assertGreater(result["islem"], 0)
        self.assertLessEqual(result["max_acik_pozisyon"], self.cfg.max_open_positions)
        self.assertEqual(set(result["sembol_pnl"]), {"X", "Y"})
        self.assertGreater(result["son_bakiye"], 0)
        self.assertGreater(result["al_tut_bakiye"], 0)
        funnel = result["giris_funnel"]
        self.assertGreaterEqual(funnel["buy_signals"], funnel["filled"])
        self.assertEqual(funnel["filled"], result["islem"])
        self.assertEqual(funnel["buy_signals"],
                         funnel["already_open"] + funnel["cooldown"]
                         + funnel["portfolio_risk"] + funnel["discipline_or_critic"]
                         + funnel["sniper_rejected"] + funnel["opportunity_rejected"]
                         + funnel["capital_rejected"] + funnel["broker_buy_failed"]
                         + funnel["filled"])
        self.assertEqual(sum(funnel["sniper_vote_patterns"].values()),
                         funnel["sniper_rejected"] + funnel["opportunity_rejected"]
                         + funnel["capital_rejected"] + funnel["broker_buy_failed"]
                         + funnel["filled"])
        self.assertEqual(sum(funnel["discipline_reasons"].values()),
                         funnel["discipline_or_critic"])
        self.assertEqual(sum(funnel["sniper_reasons"].values()),
                         funnel["sniper_rejected"])
        self.assertEqual(sum(funnel["opportunity_reasons"].values()),
                         funnel["opportunity_rejected"])
        self.assertEqual(sum(funnel["capital_reasons"].values()),
                         funnel["capital_rejected"])
        metadata = result["islemler"][0]["entry_metadata"]
        self.assertEqual(metadata["sniper_actions"],
                         {"ema": "BUY", "trend": "BUY", "breakout": "HOLD"})
        self.assertIn("defense_risk_amount", metadata)
        self.assertIn("defense_risk_limit", metadata)

    def test_sniper_guard_exposes_each_correlated_strategy_vote(self):
        result = sniper_guard.review(rising(300), "crypto", self.cfg)
        self.assertEqual(set(result["strategy_actions"]), set(strategy.NAMES))
        self.assertEqual(result["votes"],
                         sum(action == "BUY" for action in result["strategy_actions"].values()))

    def test_shared_portfolio_checks_stop_on_entry_candle(self):
        rows = [
            (0, 100.0, 101.0, 99.0, 100.0),
            (3600, 100.0, 110.0, 90.0, 100.0),
        ]
        cfg = replace(self.cfg, symbols=(("crypto", "X"),))
        buy_signal = {"action": "BUY", "atr": 1.0, "score": 1.0}

        with patch("portfolio_backtester.strategy.analyze",
                   side_effect=lambda history, name: buy_signal if history else {
                       "action": "HOLD", "atr": 0.0, "score": 0.0}), \
             patch("portfolio_backtester.sniper_guard.review",
                   return_value={"approved": True}), \
             patch("portfolio_backtester.opportunity_hunter.review",
                   return_value={"approved": True, "score": 80}), \
             patch("portfolio_backtester.capital_guardian.review",
                   return_value={"approved": True, "risk_amount": 2.0}), \
             patch("portfolio_backtester.guards.discipline", return_value=None), \
             patch("portfolio_backtester.guards.critic", return_value=None):
            result = portfolio_backtester.run({"X": ("crypto", rows)}, cfg)

        self.assertEqual(result["islem"], 1)
        self.assertEqual(result["islemler"][0]["reason"], "STOP")
        self.assertEqual(result["max_acik_pozisyon"], 1)

    def _run_portfolio_exit_case(self, exit_candle, expected_reason, expected_gap=False):
        rows = [
            (0, 100.0, 101.0, 99.0, 100.0),
            (3600, 100.0, 101.0, 99.0, 100.0),
            exit_candle,
        ]
        cfg = replace(self.cfg, symbols=(("crypto", "X"),), atr_stop=2.0,
                      reward_ratio=2.0)

        def signal_for_history(history, name):
            if len(history) == 1:
                return {"action": "BUY", "atr": 1.0, "score": 1.0}
            if len(history) >= 2:
                return {"action": "SELL", "atr": 1.0, "score": 1.0}
            return {"action": "HOLD", "atr": 0.0, "score": 0.0}

        with patch("portfolio_backtester.strategy.analyze", side_effect=signal_for_history), \
             patch("portfolio_backtester.sniper_guard.review",
                   return_value={"approved": True, "votes": 3, "voters": ["ema", "trend", "breakout"]}), \
             patch("portfolio_backtester.opportunity_hunter.review",
                   return_value={"approved": True, "score": 80, "rsi": 60}), \
             patch("portfolio_backtester.capital_guardian.review",
                   return_value={"approved": True, "risk_amount": 5.0}), \
             patch("portfolio_backtester.trend_sentinel.review",
                   return_value={"exit": expected_reason == "TREND_DONDU"}), \
             patch("portfolio_backtester.guards.discipline", return_value=None), \
             patch("portfolio_backtester.guards.critic", return_value=None):
            result = portfolio_backtester.run({"X": ("crypto", rows)}, cfg)

        self.assertEqual(result["islem"], 1)
        trade = result["islemler"][0]
        self.assertEqual(trade["reason"], expected_reason)
        if expected_gap:
            self.assertGreater(trade["stop_gap_pct"], 0.0)
        else:
            self.assertEqual(trade["stop_gap_pct"], 0.0)
        return trade

    def test_shared_portfolio_stop_exit_precedes_trend_reversal(self):
        # The same candle signals SELL and trades below the stop: classify as STOP.
        self._run_portfolio_exit_case(
            (7200, 100.0, 101.0, 97.0, 99.0), "STOP"
        )

    def test_shared_portfolio_gap_through_stop_is_recorded_separately(self):
        # The market opens below the stop while the trend signal also reverses.
        trade = self._run_portfolio_exit_case(
            (7200, 95.0, 100.0, 94.0, 96.0), "STOP", expected_gap=True
        )
        self.assertLess(trade["exit"], trade["stop"])

    def test_shared_portfolio_trend_reversal_without_stop_hit(self):
        # Trend reversal exits only when neither protective price level is hit.
        self._run_portfolio_exit_case(
            (7200, 100.0, 101.0, 99.0, 99.5), "TREND_DONDU"
        )

    def test_bot_daily_entry_limit_blocks_new_positions(self):
        rows = rising()
        cfg = replace(self.cfg, symbols=(("crypto", "X"),))
        s = broker.new_state(cfg)
        s["trades"] = [
            {"symbol": f"OLD{i}", "opened": NOW - 3600, "closed": NOW - 1800, "pnl": 1.0}
            for i in range(3)
        ]
        with patch("bot.sniper_guard.review", return_value={"approved": True}), \
             patch("bot.opportunity_hunter.review", return_value={"approved": True, "score": 80}), \
             patch("bot.capital_guardian.review", return_value={"approved": True, "risk_amount": 2.0}):
            bot.run_once(s, lambda m, n: rows, NOW, cfg)
        self.assertEqual(s["positions"], {})

    def test_cost_critic_rejects_costly_signal(self):
        cfg = replace(self.cfg, fee_rate=0.01, slippage=0.01)
        self.assertIsNotNone(guards.critic("crypto", 100.0, 0.1, cfg))

    def test_sniper_guard_rejects_insufficient_data(self):
        result = sniper_guard.review(rising(100), "crypto", self.cfg)
        self.assertFalse(result["approved"])
        self.assertEqual(result["votes"], 0)

    def test_sniper_guard_rejects_price_above_falling_ema200(self):
        rows = rising(300)
        close = rows[-1][4]
        with patch("sniper_guard.strategy.analyze", return_value={"action": "BUY", "atr": 1.0, "score": 1.0}), patch("sniper_guard.strategy.ema", side_effect=[close - 1.0, close]), patch("sniper_guard.strategy.rsi", return_value=60.0):
            result = sniper_guard.review(rows, "crypto", self.cfg)
        self.assertFalse(result["approved"])
        self.assertIn("egimli degil", result["reason"])
        self.assertLess(result["ema200_slope_pct"], 0.0)

    def test_sniper_guard_reports_positive_ema200_slope(self):
        rows = rising(300)
        close = rows[-1][4]
        with patch("sniper_guard.strategy.analyze", return_value={"action": "BUY", "atr": 1.0, "score": 1.0}), patch("sniper_guard.strategy.ema", side_effect=[close - 1.0, close - 2.0]), patch("sniper_guard.strategy.rsi", return_value=60.0):
            result = sniper_guard.review(rows, "crypto", self.cfg)
        self.assertTrue(result["approved"])
        self.assertGreater(result["ema200_slope_pct"], 0.0)

    def test_sniper_guard_rejects_correlated_ema_trend_votes_without_breakout(self):
        rows = rising(300)
        actions = {
            "ema": {"action": "BUY", "atr": 1.0, "score": 1.0},
            "trend": {"action": "BUY", "atr": 1.0, "score": 1.0},
            "breakout": {"action": "HOLD", "atr": 1.0, "score": 0.0},
        }
        with patch("sniper_guard.strategy.analyze", side_effect=lambda history, name: actions[name]), \
             patch("sniper_guard.strategy.ema", side_effect=[rows[-1][4] - 1.0, rows[-1][4] - 2.0]), \
             patch("sniper_guard.strategy.rsi", return_value=60.0):
            result = sniper_guard.review(rows, "crypto", self.cfg)
        self.assertFalse(result["approved"])
        self.assertIn("Bagimsiz teyit yok", result["reason"])
        self.assertEqual(result["independent_confirmations"], 1)

    def test_sniper_guard_accepts_breakout_plus_trend_family_confirmation(self):
        rows = rising(300)
        actions = {
            "ema": {"action": "BUY", "atr": 1.0, "score": 1.0},
            "trend": {"action": "HOLD", "atr": 1.0, "score": 0.0},
            "breakout": {"action": "BUY", "atr": 1.0, "score": 1.0},
        }
        with patch("sniper_guard.strategy.analyze", side_effect=lambda history, name: actions[name]), \
             patch("sniper_guard.strategy.ema", side_effect=[rows[-1][4] - 1.0, rows[-1][4] - 2.0]), \
             patch("sniper_guard.strategy.rsi", return_value=60.0):
            result = sniper_guard.review(rows, "crypto", self.cfg)
        self.assertTrue(result["approved"])
        self.assertEqual(result["independent_confirmations"], 2)
        self.assertIn("breakout", result["voters"])
        self.assertIn("ema", result["voters"])

    def test_sniper_guard_rejects_bear_market(self):
        rows = []
        price = 300.0
        for i in range(300):
            close = price * 0.998
            rows.append((i * 3600, price, price * 1.001, close * 0.999, close))
            price = close
        result = sniper_guard.review(rows, "crypto", self.cfg)
        self.assertFalse(result["approved"])
        self.assertIn("trend", result["reason"].lower())

    def test_resampled_split_excludes_boundary_candle(self):
        raw = market_data.demo(44, 2400, NOW)
        cut_time = raw[int(len(raw) * research.TRAIN)][0]
        rows = market_data.resample(raw, 14400)
        train_end, test_start = research.split_indices(rows, cut_time, 14400)
        self.assertLessEqual(rows[train_end - 1][0] + 14400, cut_time)
        self.assertGreaterEqual(rows[test_start][0], cut_time)
        self.assertGreaterEqual(test_start, train_end)


    def test_walk_forward_score_penalizes_inconsistent_results(self):
        consistent = [
            {"getiri": 4.0, "en_buyuk_dusus_%": 2.0, "islem": 4},
            {"getiri": 5.0, "en_buyuk_dusus_%": 2.5, "islem": 5},
            {"getiri": 6.0, "en_buyuk_dusus_%": 3.0, "islem": 4},
        ]
        inconsistent = [
            {"getiri": 8.0, "en_buyuk_dusus_%": 3.0, "islem": 5},
            {"getiri": 4.0, "en_buyuk_dusus_%": 4.0, "islem": 4},
            {"getiri": -3.0, "en_buyuk_dusus_%": 8.0, "islem": 5},
        ]
        self.assertGreater(research._robust_score(consistent),
                           research._robust_score(inconsistent))
        self.assertEqual(research._robust_score(consistent[:2]), float("-inf"))

    def test_walk_forward_folds_keep_indicator_warmup_history(self):
        rows = market_data.demo(7, 1800, NOW)
        folds = research._training_folds({"X": ("crypto", rows)}, 3600)
        self.assertEqual(len(folds), research.WALK_FORWARD_FOLDS)
        for prepared, starts in folds:
            self.assertGreaterEqual(starts["X"], 220)
            self.assertGreaterEqual(len(prepared["X"][1]) - starts["X"],
                                    strategy.MIN_CANDLES)

    def test_trend_sentinel_waits_for_minimum_history(self):
        result = trend_sentinel.review(rising(20))
        self.assertFalse(result["exit"])
        self.assertEqual(result["votes"], 0)

    def test_trend_sentinel_confirms_bearish_price_structure(self):
        rows = []
        price = 200.0
        for i in range(80):
            close = price * 0.995
            rows.append((i * 3600, price, price * 1.001, close * 0.999, close))
            price = close
        result = trend_sentinel.review(rows)
        self.assertTrue(result["exit"])
        self.assertGreaterEqual(result["votes"], 2)
        self.assertIn("lower_highs_and_lows", result["checks"])
        self.assertTrue(result["checks"]["ema20_slope_down"])

    def test_trend_sentinel_does_not_exit_in_rising_market(self):
        result = trend_sentinel.review(rising(80))
        self.assertFalse(result["exit"])


if __name__ == "__main__":
    unittest.main()
