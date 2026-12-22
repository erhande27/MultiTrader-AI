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
BREAKOUT_LOOKBACK = 25
MAX_BREAKOUT_EXTENSION_ATR = 0.75


def analyze(candles, name="ema"):
    """Yalnizca KAPANMIS mumlar verilmelidir."""
    if name not in NAMES:
        raise ValueError(f"Bilinmeyen strateji: {name}")
    if len(candles) < (MIN_CANDLES if name == "ema" else 220):
        return {"action": "HOLD", "atr": 0.0, "score": 0.0}
    window = candles[-WINDOW:]
    closes = [c[4] for c in window]
    close, volatility = closes[-1], atr(window)
    action = "HOLD"
    if name == "breakout":
        # Symmetric regime filter: no short inside a bullish regime,
        # and no long inside a bearish regime.
        ema200 = ema(closes, 200)
        ema50 = ema(closes, 50)
        strength = rsi(closes)
        prior = window[-(BREAKOUT_LOOKBACK + 1):-1]
        breakout_high = max(c[2] for c in prior)
        breakout_low = min(c[3] for c in prior)
        if volatility > 0:
            up_extension = (close - breakout_high) / volatility
            down_extension = (breakout_low - close) / volatility
            bullish_regime = close > ema200 and ema50 > ema200
            bearish_regime = close < ema200 and ema50 < ema200
            # RSI must confirm direction but avoid extreme exhaustion.
            if (bullish_regime and 50 < strength < 80
                    and close > breakout_high
                    and 0 < up_extension <= MAX_BREAKOUT_EXTENSION_ATR):
                action = "BUY"
            elif (bearish_regime and 20 < strength < 50
                    and close < breakout_low
                    and 0 < down_extension <= MAX_BREAKOUT_EXTENSION_ATR):
                action = "SELL"
        score = (close - ema200) / volatility if volatility > 0 else 0.0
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
