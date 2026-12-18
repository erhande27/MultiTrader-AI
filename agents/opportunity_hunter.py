"""FORVET: strategy-aware opportunity quality checks; never places orders."""
import strategy

def review(candles, signal, cfg):
    if len(candles) < 220:
        return {"approved": False, "reason": "Forvet: yeterli kapanmis mum yok", "score": 0.0}
    if signal.get("action") != "BUY":
        return {"approved": False, "reason": "Forvet: ana sinyal AL degil", "score": 0.0}
    closes = [c[4] for c in candles[-400:]]
    close = closes[-1]
    if close <= 0:
        return {"approved": False, "reason": "Forvet: gecersiz fiyat", "score": 0.0}
    volatility = signal.get("atr", 0.0)
    if volatility <= 0 or signal.get("score", 0.0) <= 0:
        return {"approved": False, "reason": "Forvet: sinyal gucu yetersiz", "score": 0.0}
    if cfg.reward_ratio < 1.5:
        return {"approved": False, "reason": "Forvet: risk/getiri hedefi yetersiz", "score": 0.0}

    fast, slow = strategy.ema(closes, 20), strategy.ema(closes, 50)
    long_trend = strategy.ema(closes, 200)
    strength = strategy.rsi(closes)

    if cfg.strategy == "mean_reversion":
        mean, upper, lower = strategy.bollinger(closes, 20, 2.0)
        if not (close > long_trend and close < lower and strength < 35):
            return {"approved": False, "reason": "Forvet: ortalamaya donus kurulumu dogrulanmadi", "score": 0.0}
        score = min(100.0, max(0.0, 50.0 + (mean - close) / volatility * 5.0))
        return {"approved": True, "reason": "Forvet: yukselen ana trendde asiri satim teyit edildi",
                "score": round(score, 2), "rsi": round(strength, 2)}

    if not (close > long_trend and fast > slow):
        return {"approved": False, "reason": "Forvet: trend destegi yok", "score": 0.0}
    if not 50 < strength < 80:
        return {"approved": False, "reason": f"Forvet: RSI uygun degil ({strength:.1f})", "score": 0.0}
    momentum = (fast - slow) / volatility
    score = min(100.0, max(0.0, 50.0 + momentum * 10.0))
    return {"approved": True, "reason": "Forvet: trend ve momentum onaylandi",
            "score": round(score, 2), "rsi": round(strength, 2)}
