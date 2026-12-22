"""Uc strateji: ema, trend, breakout. Mum: (zaman, acilis, yuksek, dusuk, kapanis)."""
MIN_CANDLES = 60


def ema(values, period):
    k = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result += (value - result) * k
    return result


def rsi(values, period=14):
    changes = [b - a for a, b in zip(values, values[1:])]
    gain = sum(max(c, 0) for c in changes[:period]) / period
    loss = sum(max(-c, 0) for c in changes[:period]) / period
    for c in changes[period:]:
        gain = (gain * (period - 1) + max(c, 0)) / period
        loss = (loss * (period - 1) + max(-c, 0)) / period
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100 - 100 / (1 + gain / loss)


def atr(candles, period=14):
    ranges = [max(c[2] - c[3], abs(c[2] - p[4]), abs(c[3] - p[4]))
              for p, c in zip(candles, candles[1:])]
    result = sum(ranges[:period]) / period
    for r in ranges[period:]:
        result = (result * (period - 1) + r) / period
    return result


NAMES = ("ema", "trend", "breakout")
WINDOW = 400
MAX_BREAKOUT_EXTENSION_ATR = 0.75  # reject late entries far above the breakout level


def analyze(candles, name="ema"):
    """Yalnizca KAPANMIS mumlar verilmelidir."""
    if name == "hull":
        import hull  # dairesel import olmasin
        return hull.analyze(candles)
    if name not in NAMES:
        raise ValueError(f"Bilinmeyen strateji: {name}")
    if len(candles) < (MIN_CANDLES if name == "ema" else 220):
        return {"action": "HOLD", "atr": 0.0, "score": 0.0}
    window = candles[-WINDOW:]
    closes = [c[4] for c in window]
    close, volatility = closes[-1], atr(window)
    action = "HOLD"
    if name == "breakout":
        long_trend = ema(closes, 200)
        breakout_level = max(c[2] for c in window[-49:-1])
        extension_atr = (close - breakout_level) / volatility if volatility > 0 else float("inf")
        if close < min(c[3] for c in window[-25:-1]):
            action = "SELL"
        elif (close > long_trend and volatility > 0
              and close > breakout_level
              and extension_atr <= MAX_BREAKOUT_EXTENSION_ATR):
            action = "BUY"
        score = (close - long_trend) / volatility if volatility > 0 else 0.0
    else:
        fast, slow, strength = ema(closes, 20), ema(closes, 50), rsi(closes)
        if fast > slow and close > fast and 50 < strength < 70 and volatility > 0:
            action = "BUY"
            if name == "trend" and close <= ema(closes, 200):
                action = "HOLD"
        elif fast < slow:
            action = "SELL"
        score = (fast - slow) / volatility if volatility > 0 else 0.0
    return {"action": action, "atr": volatility, "score": score}
