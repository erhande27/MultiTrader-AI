"""SNIPER GUARD: independent safety checks for paper entries."""
import strategy

MAX_ATR_FRACTION = {
    "crypto": 0.06,
    "yahoo": 0.06,
    "stock": 0.04,
    "forex": 0.015,
}

def review(candles, market, cfg, selected_signal=None):
    if len(candles) < 220:
        return {"approved": False, "reason": "Yeterli kapanmis mum yok", "votes": 0}
    close = candles[-1][4]
    if close <= 0:
        return {"approved": False, "reason": "Gecersiz son fiyat", "votes": 0}
    signal = selected_signal or strategy.analyze(candles, cfg.strategy)
    if signal.get("action") != "BUY":
        return {"approved": False, "reason": "Ana strateji AL demiyor", "votes": 0}

    closes = [c[4] for c in candles[-400:]]
    long_trend = strategy.ema(closes, 200)
    if close <= long_trend:
        return {"approved": False, "reason": "Uzun vadeli trend yukari degil", "votes": 0}

    atr_fraction = signal.get("atr", 0.0) / close
    ceiling = MAX_ATR_FRACTION.get(market, 0.04)
    if atr_fraction <= 0 or atr_fraction > ceiling:
        return {"approved": False,
                "reason": f"Volatilite limiti disinda ({atr_fraction:.2%}, limit {ceiling:.2%})",
                "votes": 0}

    # Mean reversion is deliberately not subjected to trend-following consensus:
    # its valid entry is an oversold pullback, so requiring other BUY votes would
    # structurally veto the strategy. Trend and execution-risk ceilings remain.
    if cfg.strategy != "mean_reversion":
        signals = {name: strategy.analyze(candles, name) for name in strategy.NAMES}
        votes = [name for name, item in signals.items() if item["action"] == "BUY"]
        if len(votes) < 2:
            return {"approved": False,
                    "reason": "Bagimsiz strateji teyidi yetersiz (en az 2 onay)",
                    "votes": len(votes), "voters": votes}
    else:
        votes = ["mean_reversion"]

    return {"approved": True, "reason": "Trend, volatilite ve stratejiye uygun guvenlik kontrolleri gecti",
            "votes": len(votes), "voters": votes, "atr_fraction": round(atr_fraction, 6)}
