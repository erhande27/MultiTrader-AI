"""Shared-cash portfolio backtest across all configured markets.

Signals use only candles that closed before the current candle. All symbols
share one broker state, one cash balance, and one set of portfolio risk limits.
"""
import broker
import guards
import risk_manager
import sniper_guard
import trend_sentinel
from agents import capital_guardian, opportunity_hunter
import strategy
from config import CONFIG, for_market
from bot import day_of


def _count_reason(bucket, reason):
    """Count a gate's exact rejection reason without losing the original text."""
    key = str(reason or "neden belirtilmedi")
    bucket[key] = bucket.get(key, 0) + 1


def buy_and_hold(data, starts, cfg=CONFIG):
    """Equal-weight baseline with one buy and one liquidation per asset."""
    if not data:
        return cfg.starting_capital
    allocation = cfg.starting_capital / len(data)
    total = 0.0
    for symbol, (market, rows) in data.items():
        start = starts.get(symbol, 0)
        if start >= len(rows):
            total += allocation
            continue
        first, last = rows[start], rows[-1]
        c = for_market(cfg, market)
        entry = first[1] * (1 + c.slippage)
        qty = allocation / (entry * (1 + c.fee_rate))
        exit_price = last[4] * (1 - c.slippage)
        total += qty * exit_price * (1 - c.fee_rate)
    return total


def run(data, cfg=CONFIG, starts=None):
    """Run every asset through one shared $ portfolio; starts preserve warm-up history."""
    starts = starts or {}
    state = broker.new_state(cfg)
    histories = {symbol: rows[:starts.get(symbol, 0)] for symbol, (_, rows) in data.items()}
    timeline = {}
    markets = {}
    for symbol, (market, rows) in data.items():
        markets[symbol] = market
        for candle in rows[starts.get(symbol, 0):]:
            timeline.setdefault(candle[0], {})[symbol] = candle

    curve = [cfg.starting_capital]
    max_positions = 0
    funnel = {
        "buy_signals": 0,
        "already_open": 0,
        "cooldown": 0,
        "portfolio_risk": 0,
        "discipline_or_critic": 0,
        "sniper_rejected": 0,
        "opportunity_rejected": 0,
        "capital_rejected": 0,
        "broker_buy_failed": 0,
        "filled": 0,
        "sniper_vote_patterns": {},
        "discipline_reasons": {},
        "sniper_reasons": {},
        "opportunity_reasons": {},
        "capital_reasons": {},
    }
    for timestamp in sorted(timeline):
        current = timeline[timestamp]
        candidates = []

        # First manage existing positions. The signal sees only prior candles.
        for symbol, candle in current.items():
            history = histories[symbol]
            signal = strategy.analyze(history[-strategy.WINDOW:], cfg.strategy) if history else {
                "action": "HOLD", "atr": 0.0, "score": 0.0
            }
            position = state["positions"].get(symbol)
            market_cfg = for_market(cfg, markets[symbol])
            if signal["action"] == "BUY":
                funnel["buy_signals"] += 1
                if position:
                    funnel["already_open"] += 1
            if position:
                hit = None
                # Protective price exits take priority over a strategy reversal.
                # If the candle gaps through the stop, broker.exit_price records
                # the opening price; if stop and target both trade, it records STOP.
                hit = broker.exit_price(position, candle)
                if hit is None and history:
                    trend_check = trend_sentinel.review(history)
                    if trend_check["exit"]:
                        hit = (candle[1], "TREND_DONDU")
                if hit:
                    broker.sell(state, symbol, hit[0], hit[1], timestamp, market_cfg)
                    state["cooldown"][symbol] = timestamp
                else:
                    position["last_price"] = candle[4]
            elif signal["action"] == "BUY":
                candidates.append((signal["score"], symbol, candle, signal))

        total = broker.equity(state)
        risk_manager.update_limits(state, total, day_of(timestamp), cfg)

        # Best-scoring candidates compete for the same cash and position slots.
        ordered_candidates = sorted(candidates, reverse=True)
        for candidate_index, (_, symbol, candle, signal) in enumerate(ordered_candidates):
            if timestamp <= state["cooldown"].get(symbol, -1):
                funnel["cooldown"] += 1
                continue
            total = broker.equity(state)
            if risk_manager.block_reason(state, total, cfg):
                # Classify every remaining candidate at its first blocking gate.
                # Do not label cooldown-blocked candidates as portfolio-risk rejects.
                for _, pending_symbol, _, _ in ordered_candidates[candidate_index:]:
                    if timestamp <= state["cooldown"].get(pending_symbol, -1):
                        funnel["cooldown"] += 1
                    else:
                        funnel["portfolio_risk"] += 1
                break
            reason = guards.discipline(state, timestamp) or guards.critic(
                markets[symbol], candle[1], signal["atr"], cfg
            )
            if reason:
                funnel["discipline_or_critic"] += 1
                _count_reason(funnel["discipline_reasons"], reason)
                continue
            market_cfg = for_market(cfg, markets[symbol])
            history = histories[symbol][-strategy.WINDOW:]

            # Match the live paper bot: Sniper, Forvet and Defans must all approve.
            guard = sniper_guard.review(history, markets[symbol], market_cfg, signal)
            votes = tuple(sorted(guard.get("voters", [])))
            pattern = "+".join(votes) if votes else "no_votes"
            funnel["sniper_vote_patterns"][pattern] = (
                funnel["sniper_vote_patterns"].get(pattern, 0) + 1)
            if not guard["approved"]:
                funnel["sniper_rejected"] += 1
                _count_reason(funnel["sniper_reasons"], guard.get("reason"))
                continue

            attack = opportunity_hunter.review(history, signal, market_cfg)
            if not attack["approved"]:
                funnel["opportunity_rejected"] += 1
                _count_reason(funnel["opportunity_reasons"], attack.get("reason"))
                continue

            stop = candle[1] - market_cfg.atr_stop * signal["atr"]
            defense = capital_guardian.review(
                state, total, candle[1], stop, market_cfg
            )
            if not defense["approved"]:
                funnel["capital_rejected"] += 1
                _count_reason(funnel["capital_reasons"], defense.get("reason"))
                continue

            closes = [row[4] for row in history[-strategy.WINDOW:]]
            ema200 = strategy.ema(closes, 200) if len(closes) >= 200 else 0.0
            entry_price = candle[1]
            atr_value = float(signal.get("atr", 0.0))
            entry_metadata = {
                "strategy": cfg.strategy,
                "signal_score": round(float(signal.get("score", 0.0)), 6),
                "atr": round(atr_value, 8),
                "atr_fraction": round(atr_value / entry_price, 6) if entry_price > 0 else 0.0,
                "rsi": round(strategy.rsi(closes), 2) if len(closes) >= 15 else None,
                "ema200_gap_pct": round((entry_price / ema200 - 1) * 100, 3) if ema200 > 0 else None,
                "sniper_votes": int(guard.get("votes", 0)),
                "sniper_voters": list(guard.get("voters", [])),
                "sniper_actions": dict(guard.get("strategy_actions", {})),
                "defense_risk_amount": defense.get("risk_amount"),
                "defense_risk_limit": defense.get("risk_limit"),
                "opportunity_score": attack.get("score"),
                "opportunity_rsi": attack.get("rsi"),
            }
            position = broker.buy(state, symbol, candle[1], signal["atr"],
                                  timestamp, market_cfg, entry_metadata=entry_metadata)
            if position:
                funnel["filled"] += 1
                max_positions = max(max_positions, len(state["positions"]))
                # Entry is filled at this candle's open, so its remaining range
                # must be checked for stop/target hits before advancing time.
                hit = broker.exit_price(position, candle)
                if hit:
                    broker.sell(state, symbol, hit[0], hit[1], timestamp, market_cfg)
                    state["cooldown"][symbol] = timestamp
                else:
                    position["last_price"] = candle[4]
            else:
                funnel["broker_buy_failed"] += 1

        # Current candle becomes history only after all decisions at this timestamp.
        for symbol, candle in current.items():
            histories[symbol].append(candle)
            if symbol in state["positions"]:
                state["positions"][symbol]["last_price"] = candle[4]

        total = broker.equity(state)
        risk_manager.update_limits(state, total, day_of(timestamp), cfg)
        curve.append(total)

    # Liquidate at each asset's last observed close for a conservative realized result.
    last_time = max(timeline) if timeline else 0
    for symbol in list(state["positions"]):
        position = state["positions"][symbol]
        broker.sell(state, symbol, position["last_price"], "TEST_SONU",
                    last_time, for_market(cfg, markets[symbol]))
    curve.append(broker.equity(state))

    peak, drawdown = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)

    trades = state["trades"]
    pnl_by_symbol = {symbol: 0.0 for symbol in data}
    for trade in trades:
        pnl_by_symbol[trade["symbol"]] += trade["pnl"]

    return {
        "son_bakiye": round(broker.equity(state), 2),
        "getiri": (broker.equity(state) / cfg.starting_capital - 1) * 100,
        "al_tut_bakiye": round(buy_and_hold(data, starts, cfg), 2),
        "al_tut_getiri": (buy_and_hold(data, starts, cfg) / cfg.starting_capital - 1) * 100,
        "islem": len(trades),
        "kazanma_%": round(100 * sum(t["pnl"] > 0 for t in trades) / len(trades), 1) if trades else 0.0,
        "en_buyuk_dusus_%": round(100 * drawdown, 2),
        "kilitlendi": state["halted"],
        "max_acik_pozisyon": max_positions,
        "sembol_pnl": {s: round(v, 2) for s, v in pnl_by_symbol.items()},
        # Preserve auditable closed-trade detail for post-run diagnosis.
        "islemler": [dict(trade) for trade in trades],
        # Funnel counters explain where BUY candidates are rejected; they do
        # not alter entry decisions, sizing, exits, or portfolio accounting.
        "giris_funnel": funnel,
    }
