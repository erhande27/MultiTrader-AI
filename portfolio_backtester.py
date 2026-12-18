"""Shared-cash portfolio backtest across all configured markets.

Signals use only candles that closed before the current candle. All symbols
share one broker state, one cash balance, and one set of portfolio risk limits.
"""
import broker
import guards
import risk_manager
import preventive_stop
import pre_entry_guard
import sniper_guard
from agents import capital_guardian, opportunity_hunter
import strategy
from config import CONFIG, for_market
from bot import day_of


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


def _review_pre_entry(histories, symbol):
    """Run the pre-entry veto on this candidate's own completed-candle history."""
    history = histories[symbol][-strategy.WINDOW:]
    return pre_entry_guard.review(history)


def _close_if_entry_candle_hit(state, symbol, candle, timestamp, cfg=CONFIG):
    """Apply stop/target to price movement AFTER a position is opened in this candle.

    The entry is assumed at candle open. If both stop and target are touched,
    broker.exit_price deliberately gives priority to the stop (conservative OHLC
    assumption). This prevents the backtest from ignoring same-candle losses.
    """
    position = state["positions"].get(symbol)
    if not position:
        return None
    hit = broker.exit_price(position, candle)
    if not hit:
        position["last_price"] = candle[4]
        return None
    trade = broker.sell(state, symbol, hit[0], hit[1], timestamp, cfg)
    state["cooldown"][symbol] = timestamp
    return trade


def run(data, cfg=CONFIG, starts=None, use_preventive_stop=False):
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
            if position:
                # Hard stop/target stays independent and has priority. The
                # preventive sentinel then evaluates completed post-entry bars.
                hit = broker.exit_price(position, candle)
                if not hit:
                    early = (preventive_stop.review(position, history, candle[1])
                            if use_preventive_stop else {"should_exit": False})
                    if early["should_exit"]:
                        hit = (candle[1], "ONLEYICI_STOP")
                if not hit and signal["action"] == "SELL":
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
        for _, symbol, candle, signal in sorted(candidates, reverse=True):
            if symbol in state["positions"]:
                continue
            if timestamp <= state["cooldown"].get(symbol, -1):
                continue
            total = broker.equity(state)
            if risk_manager.block_reason(state, total, cfg):
                break
            reason = guards.discipline(state, timestamp) or guards.critic(
                markets[symbol], candle[1], signal["atr"], cfg
            )
            if reason:
                continue
            # Screen each candidate with its own symbol history, not the last
            # symbol visited in the preceding position-management loop.
            early_warning = _review_pre_entry(histories, symbol)
            if not early_warning["approved"]:
                continue
            market_cfg = for_market(cfg, markets[symbol])
            history = histories[symbol][-strategy.WINDOW:]

            # Match the live paper bot: Sniper, Forvet and Defans must all approve.
            guard = sniper_guard.review(history, markets[symbol], market_cfg, signal)
            if not guard["approved"]:
                continue

            attack = opportunity_hunter.review(history, signal, market_cfg)
            if not attack["approved"]:
                continue

            stop = candle[1] - market_cfg.atr_stop * signal["atr"]
            defense = capital_guardian.review(
                state, total, candle[1], stop, market_cfg
            )
            if not defense["approved"]:
                continue

            position = broker.buy(state, symbol, candle[1], signal["atr"],
                                  timestamp, market_cfg)
            if position:
                max_positions = max(max_positions, len(state["positions"]))
                # The trade entered at this candle's open. Its remaining OHLC
                # movement must be checked immediately, not ignored until next bar.
                _close_if_entry_candle_hit(
                    state, symbol, candle, timestamp, market_cfg
                )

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
    }
