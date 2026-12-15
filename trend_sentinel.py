"""Independent open-position trend monitor based on price structure.

This is an exit-only observer. It does not place orders and does not reuse
the entry bots' RSI/EMA20-vs-EMA50 voting logic.
"""


def review(candles, min_candles=30):
    """Return a confirmed bearish deterioration or a HOLD decision.

    Three independent price-action checks are evaluated:
    1) close below EMA20,
    2) EMA20 lower than its value five completed candles ago,
    3) lower highs AND lower lows over the latest three completed candles.

    A reversal requires at least two checks. Fewer than min_candles means
    insufficient evidence and therefore HOLD (never an exit).
    """
    if len(candles) < min_candles:
        return {
            "exit": False,
            "reason": "Yeterli kapanmis mum yok",
            "checks": {},
            "votes": 0,
        }

    closes = [float(c[4]) for c in candles]
    highs = [float(c[2]) for c in candles]
    lows = [float(c[3]) for c in candles]

    def ema(values, period):
        alpha = 2.0 / (period + 1)
        value = sum(values[:period]) / period
        for item in values[period:]:
            value += alpha * (item - value)
        return value

    ema_now = ema(closes[-25:], 20)
    ema_previous = ema(closes[-30:-5], 20)
    lower_highs = highs[-1] < highs[-2] < highs[-3]
    lower_lows = lows[-1] < lows[-2] < lows[-3]
    checks = {
        "close_below_ema20": closes[-1] < ema_now,
        "ema20_slope_down": ema_now < ema_previous,
        "lower_highs_and_lows": lower_highs and lower_lows,
    }
    votes = sum(checks.values())
    return {
        "exit": votes >= 2,
        "reason": "Bagimsiz trend bozulmasi dogrulandi" if votes >= 2
                  else "Trend bozulmasi yeterince dogrulanmadi",
        "checks": checks,
        "votes": votes,
    }
