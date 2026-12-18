"""Shared-cash portfolio backtest across all configured markets.

Signals are evaluated only at completed strategy-timeframe boundaries. Position
stops and targets are checked on the underlying hourly candles, so a 4h signal
cannot hide an earlier intrabar stop/target event.
"""
import broker
import guards
import risk_manager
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


def run(data, cfg=CONFIG, starts=None, execution_data=None):
    """Run a shared-cash portfolio.

    `data` contains strategy-timeframe candles. Optional `execution_data`
    contains hourly candles for stop/target execution. If omitted, strategy
    candles are also used for execution (backward-compatible fallback).
    """
    starts = starts or {}
    state = broker.new_state(cfg)
    histories = {symbol: rows[:starts.get(symbol, 0)] for symbol, (_, rows) in data.items()}
    strategy_timeline = {}
    execution_timeline = {}
    markets = {}

    for symbol, (market, rows) in data.items():
        markets[symbol] = market
        for candle in rows[starts.get(symbol, 0):]:
            strategy_timeline.setdefault(candle[0], {})[symbol] = candle

        fills = (execution_data or {}).get(symbol)
        if fills is None:
            fills = rows[starts.get(symbol, 0):]
        for candle in fills:
            execution_timeline.setdefault(candle[0], {})[symbol] = candle

    curve = [cfg.starting_capital]
    equity_curve = [(None, cfg.starting_capital)]
    max_positions = 0
    timestamps = sorted(set(strategy_timeline) | set(execution_timeline))

    for timestamp in timestamps:
        strategy_current = strategy_timeline.get(timestamp, {})
        execution_current = execution_timeline.get(timestamp, {})
        candidates = []

        # Strategy decisions occur only at strategy-timeframe boundaries.
        # They use history strictly before the current aggregate candle.
        for symbol, candle in strategy_current.items():
            history = histories[symbol]
            signal = strategy.analyze(history[-strategy.WINDOW:], cfg.strategy) if history else {
                "action": "HOLD", "atr": 0.0, "score": 0.0
            }
            position = state["positions"].get(symbol)
            if position and signal["action"] == "SELL":
                execution_candle = execution_current.get(symbol, candle)
                broker.sell(state, symbol, execution_candle[1], "TREND_DONDU",
                            timestamp, for_market(cfg, markets[symbol]))
                state["cooldown"][symbol] = timestamp
            elif not position and signal["action"] == "BUY":
                candidates.append((signal["score"], symbol, candle, signal))

        # First manage positions that existed before this timestamp on the
        # finer execution candles. A gap is filled at the hourly open; an
        # intrabar touch is filled at the stop/target, not the later 4h open.
        for symbol, candle in execution_current.items():
            position = state["positions"].get(symbol)
            if not position:
                continue
            position.setdefault("hourly_path", []).append(candle)
            hit = broker.exit_price(position, candle)
            if hit:
                broker.sell(state, symbol, hit[0], hit[1], timestamp,
                            for_market(cfg, markets[symbol]))
                state["cooldown"][symbol] = timestamp
            else:
                position["last_price"] = candle[4]

        total = broker.equity(state)
        risk_manager.update_limits(state, total, day_of(timestamp), cfg)

        newly_opened = set()
        # Candidates compete for shared cash and position slots.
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
            market_cfg = for_market(cfg, markets[symbol])
            history = histories[symbol][-strategy.WINDOW:]
            guard = sniper_guard.review(history, markets[symbol], market_cfg, signal)
            if not guard["approved"]:
                continue
            attack = opportunity_hunter.review(history, signal, market_cfg)
            if not attack["approved"]:
                continue
            stop = candle[1] - market_cfg.atr_stop * signal["atr"]
            defense = capital_guardian.review(state, total, candle[1], stop, market_cfg)
            if not defense["approved"]:
                continue
            position = broker.buy(state, symbol, candle[1], signal["atr"],
                                  timestamp, market_cfg)
            if position:
                newly_opened.add(symbol)
                max_positions = max(max_positions, len(state["positions"]))

        # The first hourly candle begins at the strategy candle's open. Check
        # newly opened positions against its post-entry range as well.
        for symbol in newly_opened:
            candle = execution_current.get(symbol)
            if candle is None:
                continue
            position = state["positions"].get(symbol)
            if not position:
                continue
            position.setdefault("hourly_path", []).append(candle)
            hit = broker.exit_price(position, candle)
            if hit:
                broker.sell(state, symbol, hit[0], hit[1], timestamp,
                            for_market(cfg, markets[symbol]))
                state["cooldown"][symbol] = timestamp
            else:
                position["last_price"] = candle[4]

        # Current aggregate candle is appended only after decisions at its open;
        # it becomes usable signal history at the next strategy boundary.
        for symbol, candle in strategy_current.items():
            histories[symbol].append(candle)

        total = broker.equity(state)
        risk_manager.update_limits(state, total, day_of(timestamp), cfg)
        curve.append(total)
        equity_curve.append((timestamp, total))

    # Liquidate at the last observed execution close.
    last_time = max(timestamps) if timestamps else 0
    for symbol in list(state["positions"]):
        position = state["positions"][symbol]
        broker.sell(state, symbol, position["last_price"], "TEST_SONU",
                    last_time, for_market(cfg, markets[symbol]))
    curve.append(broker.equity(state))
    if timestamps:
        equity_curve.append((last_time, broker.equity(state)))

    peak, drawdown = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)

    trades = state["trades"]
    pnl_by_symbol = {symbol: 0.0 for symbol in data}
    for trade in trades:
        pnl_by_symbol[trade["symbol"]] += trade["pnl"]

    baseline = buy_and_hold(data, starts, cfg)
    return {
        "son_bakiye": round(broker.equity(state), 2),
        "getiri": (broker.equity(state) / cfg.starting_capital - 1) * 100,
        "al_tut_bakiye": round(baseline, 2),
        "al_tut_getiri": (baseline / cfg.starting_capital - 1) * 100,
        "islem": len(trades),
        "kazanma_%": round(100 * sum(t["pnl"] > 0 for t in trades) / len(trades), 1) if trades else 0.0,
        "en_buyuk_dusus_%": round(100 * drawdown, 2),
        "kilitlendi": state["halted"],
        "max_acik_pozisyon": max_positions,
        "sembol_pnl": {s: round(v, 2) for s, v in pnl_by_symbol.items()},
        "islemler": [dict(trade) for trade in trades],
        "equity_curve": equity_curve,
    }
