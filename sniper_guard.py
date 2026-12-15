"""SNIPER GUARD: trade-entry sentinels. Paper-only decision filter."""
import strategy

# Conservative volatility ceilings as fractions of price, used as safety filters.
MAX_ATR_FRACTION = {
    "crypto": 0.06,
    "yahoo": 0.06,
    "stock": 0.04,
    "forex": 0.015,
}


def review(candles, market, cfg, selected_signal=None):
    """Return an auditable approval/veto. Never creates or sends orders."""
    if len(candles) < 220:
        return {"approved": False, "reason": "Yeterli kapanmis mum yok", "votes": 0}

    close = candles[-1][4]
    if close <= 0:
        return {"approved": False, "reason": "Gecersiz son fiyat", "votes": 0}

    signals = {name: strategy.analyze(candles, name) for name in strategy.NAMES}
    strategy_actions = {name: signal["action"] for name, signal in signals.items()}
    votes = [name for name, signal in signals.items() if signal["action"] == "BUY"]
    if selected_signal is not None and selected_signal.get("action") != "BUY":
        return {"approved": False, "reason": "Ana strateji AL demiyor", "votes": len(votes),
                "voters": votes, "strategy_actions": strategy_actions}

    long_trend = strategy.ema([c[4] for c in candles[-400:]], 200)
    if close <= long_trend:
        return {"approved": False, "reason": "Uzun vadeli trend yukari degil", "votes": len(votes),
                "voters": votes, "strategy_actions": strategy_actions}

    if len(votes) < 2:
        return {
            "approved": False,
            "reason": "Uzman botlar ayni fikirde degil (2/3 onay gerekli)",
            "votes": len(votes),
            "voters": votes,
            "strategy_actions": strategy_actions,
        }

    signal = selected_signal or signals[cfg.strategy]
    atr_fraction = signal.get("atr", 0.0) / close
    ceiling = MAX_ATR_FRACTION.get(market, 0.04)
    if atr_fraction <= 0 or atr_fraction > ceiling:
        return {
            "approved": False,
            "reason": f"Volatilite limiti disinda ({atr_fraction:.2%}, limit {ceiling:.2%})",
            "votes": len(votes),
            "voters": votes,
            "strategy_actions": strategy_actions,
        }

    return {
        "approved": True,
        "reason": "2/3 strateji onayi + yukari trend + volatilite filtresi",
        "votes": len(votes),
        "voters": votes,
        "strategy_actions": strategy_actions,
        "atr_fraction": round(atr_fraction, 6),
    }
