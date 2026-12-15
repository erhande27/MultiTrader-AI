"""FORVET: opportunity-quality filter. Paper-only; never places orders."""
import strategy


def review(candles, signal, cfg):
    """Approve only a positive, non-overheated long setup."""
    if len(candles) < 220:
        return {"approved": False, "reason": "Forvet: yeterli kapanmis mum yok", "score": 0.0}
    if signal.get("action") != "BUY":
        return {"approved": False, "reason": "Forvet: ana sinyal AL degil", "score": 0.0}

    closes = [c[4] for c in candles[-400:]]
    close = closes[-1]
    if close <= 0:
        return {"approved": False, "reason": "Forvet: gecersiz fiyat", "score": 0.0}

    fast = strategy.ema(closes, 20)
    slow = strategy.ema(closes, 50)
    long_trend = strategy.ema(closes, 200)
    strength = strategy.rsi(closes)
    volatility = signal.get("atr", 0.0)

    if not (close > long_trend and fast > slow):
        return {"approved": False, "reason": "Forvet: trend destegi yok", "score": 0.0}
    if not 50 < strength < 75:
        return {"approved": False, "reason": f"Forvet: RSI uygun degil ({strength:.1f})", "score": 0.0}
    if volatility <= 0 or signal.get("score", 0.0) <= 0:
        return {"approved": False, "reason": "Forvet: momentum zayif", "score": 0.0}
    if cfg.reward_ratio < 1.5:
        return {"approved": False, "reason": "Forvet: risk/getiri hedefi yetersiz", "score": 0.0}

    momentum = (fast - slow) / volatility
    score = min(100.0, max(0.0, 50.0 + momentum * 10.0))
    return {
        "approved": True,
        "reason": "Forvet: pozitif trend, momentum ve RSI onaylandi",
        "score": round(score, 2),
        "rsi": round(strength, 2),
    }
