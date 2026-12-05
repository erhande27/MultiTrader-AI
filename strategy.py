"""EMA trend + RSI giris, trend donusunde cikis. Mum: (zaman, acilis, yuksek, dusuk, kapanis)."""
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


def analyze(candles):
    """Yalnizca KAPANMIS mumlar verilmelidir."""
    if len(candles) < MIN_CANDLES:
        return {"action": "HOLD", "atr": 0.0, "score": 0.0}
    window = candles[-200:]
    closes = [c[4] for c in window]
    fast, slow = ema(closes, 20), ema(closes, 50)
    strength, volatility = rsi(closes), atr(window)
    action = "HOLD"
    if fast > slow and closes[-1] > fast and 50 < strength < 70 and volatility > 0:
        action = "BUY"
    elif fast < slow:
        action = "SELL"
    score = (fast - slow) / volatility if volatility > 0 else 0.0
    return {"action": action, "atr": volatility, "score": score}
