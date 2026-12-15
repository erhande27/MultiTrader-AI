"""Gecmis veri testi. Canli botla ayni strateji, risk ve broker kodunu kullanir."""
import broker
import guards
import risk_manager
import strategy
import sniper_guard
from bot import day_of
from config import CONFIG


def run(symbol, candles, cfg=CONFIG, start=0, market="crypto"):
    state = broker.new_state(cfg)
    curve = [cfg.starting_capital]
    for i in range(max(start, strategy.MIN_CANDLES), len(candles)):
        candle = candles[i]
        signal = strategy.analyze(candles[max(0, i - strategy.WINDOW):i], cfg.strategy)  # gelecegi gormez
        p = state["positions"].get(symbol)
        if p and signal["action"] == "SELL":
            broker.sell(state, symbol, candle[1], "TREND_DONDU", candle[0], cfg)
        elif not p and signal["action"] == "BUY":
            risk_manager.update_limits(state, broker.equity(state), day_of(candle[0]), cfg)
            guard = sniper_guard.review(candles[max(0, i - strategy.WINDOW):i], market, cfg, signal)
            cost_veto = guards.critic(market, candle[1], signal["atr"], cfg)
            if guard["approved"] and not cost_veto:
                broker.buy(state, symbol, candle[1], signal["atr"], candle[0], cfg)
        p = state["positions"].get(symbol)
        if p:
            hit = broker.exit_price(p, candle)
            if hit:
                broker.sell(state, symbol, hit[0], hit[1], candle[0], cfg)
            else:
                p["last_price"] = candle[4]
        total = broker.equity(state)
        risk_manager.update_limits(state, total, day_of(candle[0]), cfg)
        curve.append(total)
    if symbol in state["positions"]:
        broker.sell(state, symbol, candles[-1][4], "TEST_SONU", candles[-1][0], cfg)
        curve.append(broker.equity(state))
    peak, drawdown = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
    trades = state["trades"]
    wins = sum(t["pnl"] > 0 for t in trades)
    return {"sembol": symbol, "son_bakiye": round(broker.equity(state), 2),
            "islem": len(trades), "kazanma_%": round(100 * wins / len(trades), 1) if trades else 0,
            "en_buyuk_dusus_%": round(100 * drawdown, 2), "kilitlendi": state["halted"]}
