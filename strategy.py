"""Independent long-only strategy families. Candle: (timestamp, open, high, low, close)."""
MIN_CANDLES = 60
WINDOW = 400
MAX_BREAKOUT_EXTENSION_ATR = 0.75

def ema(values, period):
    if len(values) < period:
        raise ValueError("ema requires at least period values")
    k = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result += (value - result) * k
    return result

def rsi(values, period=14):
    if len(values) <= period:
        return 50.0
    changes = [b - a for a, b in zip(values, values[1:])]
    gain = sum(max(c, 0) for c in changes[:period]) / period
    loss = sum(max(-c, 0) for c in changes[:period]) / period
    for change in changes[period:]:
        gain = (gain * (period - 1) + max(change, 0)) / period
        loss = (loss * (period - 1) + max(-change, 0)) / period
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100 - 100 / (1 + gain / loss)

def atr(candles, period=14):
    if len(candles) <= period:
        return 0.0
    ranges = [max(c[2] - c[3], abs(c[2] - p[4]), abs(c[3] - p[4]))
              for p, c in zip(candles, candles[1:])]
    result = sum(ranges[:period]) / period
    for value in ranges[period:]:
        result = (result * (period - 1) + value) / period
    return result

def bollinger(values, period=20, deviations=2.0):
    if len(values) < period:
        raise ValueError("bollinger requires at least period values")
    sample = values[-period:]
    mean = sum(sample) / period
    variance = sum((value - mean) ** 2 for value in sample) / period
    width = deviations * variance ** 0.5
    return mean, mean + width, mean - width

NAMES = ("ema", "trend", "breakout", "mean_reversion", "volatility_expansion")

def analyze(candles, name="ema"):
    """Use completed candles only; all strategies emit BUY, SELL (close long), or HOLD."""
    if name not in NAMES:
        raise ValueError(f"Unknown strategy: {name}")
    minimum = 220 if name != "ema" else MIN_CANDLES
    if len(candles) < minimum:
        return {"action": "HOLD", "atr": 0.0, "score": 0.0}
    window = candles[-WINDOW:]
    closes = [c[4] for c in window]
    close, volatility = closes[-1], atr(window)
    if volatility <= 0:
        return {"action": "HOLD", "atr": 0.0, "score": 0.0}

    action, score = "HOLD", 0.0
    # The basic EMA strategy is intentionally usable with its 60-candle warmup;
    # only families that explicitly depend on the 200-period regime need it.
    long_trend = ema(closes, 200) if name != "ema" else None

    if name in ("ema", "trend"):
        fast, slow, strength = ema(closes, 20), ema(closes, 50), rsi(closes)
        if fast > slow and close > fast and 50 < strength < 70:
            action = "BUY"
            if name == "trend" and close <= long_trend:
                action = "HOLD"
        elif fast < slow:
            action = "SELL"
        score = (fast - slow) / volatility

    elif name == "breakout":
        breakout_level = max(c[2] for c in window[-49:-1])
        extension_atr = (close - breakout_level) / volatility
        if close < min(c[3] for c in window[-25:-1]):
            action = "SELL"
        elif (close > long_trend and close > breakout_level
              and 0 < extension_atr <= MAX_BREAKOUT_EXTENSION_ATR):
            action = "BUY"
        score = (close - long_trend) / volatility

    elif name == "mean_reversion":
        mean, upper, lower = bollinger(closes, 20, 2.0)
        strength = rsi(closes)
        # Buy a statistically stretched pullback only while the secular trend is up.
        if close > long_trend and close < lower and strength < 35:
            action = "BUY"
        elif close >= mean or strength >= 55:
            action = "SELL"
        score = (mean - close) / volatility

    elif name == "volatility_expansion":
        prior = window[-21:-1]
        prior_high = max(c[2] for c in prior)
        prior_low = min(c[3] for c in prior)
        prior_ranges = sorted(c[2] - c[3] for c in prior)
        median_range = prior_ranges[len(prior_ranges) // 2]
        current_range = window[-1][2] - window[-1][3]
        expansion = current_range >= 1.5 * median_range
        if close < prior_low:
            action = "SELL"
        elif close > long_trend and close > prior_high and expansion:
            action = "BUY"
        score = (close - prior_high) / volatility if expansion else 0.0

    return {"action": action, "atr": volatility, "score": score}
