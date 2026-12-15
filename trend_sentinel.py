"""Independent open-position trend monitor based on completed price action.

This is an exit-only observer. It does not reuse entry-bot RSI/EMA crossover
votes. It returns a recommendation; protective broker stops remain separate.
"""


def review(candles, min_candles=30):
    """Confirm bearish deterioration using at least two of three checks.

    Checks:
    1) latest close is below the 20-period EMA;
    2) the 20-period EMA is lower than it was five completed candles ago;
    3) the latest three completed candles form strictly lower highs and lows.

    EMA is calculated continuously over the available history, avoiding the
    artificial slope caused by independently reseeding two short EMA windows.
    Insufficient history always returns HOLD.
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

    alpha = 2.0 / 21.0
    ema_values = [closes[0]]
    for close in closes[1:]:
        ema_values.append(ema_values[-1] + alpha * (close - ema_values[-1]))

    ema_now = ema_values[-1]
    ema_previous = ema_values[-6]
    lower_highs = highs[-1] < highs[-2] < highs[-3]
    lower_lows = lows[-1] < lows[-2] < lows[-3]
    checks = {
        "close_below_ema20": closes[-1] < ema_now,
        "ema20_slope_down": ema_now < ema_previous,
        "lower_highs_and_lows": lower_highs and lower_lows,
    }
    votes = sum(checks.values())
    confirmed = votes >= 2
    return {
        "exit": confirmed,
        "reason": "Bagimsiz trend bozulmasi dogrulandi" if confirmed
                  else "Trend bozulmasi yeterince dogrulanmadi",
        "checks": checks,
        "votes": votes,
    }
