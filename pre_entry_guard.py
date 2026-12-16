"""Pre-entry danger detector. Closed-candle only; vetoes new entries, never exits."""
import strategy

MIN_CANDLES = 30
BEARISH_BODY_FRACTION = 0.65
CLOSE_NEAR_LOW_FRACTION = 0.20
RANGE_SHOCK_MULTIPLIER = 2.5


def review(candles):
    """Return an auditable early-warning decision from completed candles only."""
    if len(candles) < MIN_CANDLES:
        return {"approved": False, "reason": "Erken uyari: yeterli kapanmis mum yok",
                "signals": []}

    recent = candles[-30:]
    closes = [c[4] for c in recent]
    last = recent[-1]
    _, opening, high, low, close = last
    candle_range = max(high - low, 1e-12)
    body_fraction = (opening - close) / candle_range
    close_location = (close - low) / candle_range

    signals = []
    fast = strategy.ema(closes, 9)
    slow = strategy.ema(closes, 21)
    three_bar_return = closes[-1] / closes[-4] - 1 if closes[-4] > 0 else 0.0

    # Momentum deterioration is actionable only when price is also falling.
    if fast < slow and close < fast and three_bar_return < 0:
        signals.append("KISA_VADE_MOMENTUM_ZAYIFLADI")

    # A completed bearish impulse closing near its low is an immediate warning.
    if (close < opening and body_fraction >= BEARISH_BODY_FRACTION
            and close_location <= CLOSE_NEAR_LOW_FRACTION):
        signals.append("SERT_SATICILI_MUM")

    # Detect an exceptional bearish range expansion against the preceding 20 bars.
    prior_ranges = [max(c[2] - c[3], 1e-12) for c in recent[-21:-1]]
    baseline = sorted(prior_ranges)[len(prior_ranges) // 2]
    if (close < opening and candle_range >= RANGE_SHOCK_MULTIPLIER * baseline
            and close < closes[-2]):
        signals.append("ASIRI_ASAGI_VOLATILITE")

    if signals:
        return {"approved": False,
                "reason": "Erken uyari alimi engelledi: " + ", ".join(signals),
                "signals": signals}
    return {"approved": True, "reason": "Erken uyari: belirgin dusus tehlikesi yok",
            "signals": []}
