"""Pre-emptive exit sentinel for long paper positions.

Uses only completed candles after entry. It is an additional safety layer;
the broker's hard stop remains independent and authoritative.
"""
import strategy

MIN_CANDLES = 22
LOSS_TRIGGER_R = 0.15


def review(position, candles, current_price=None):
    """Return an auditable early-exit decision without changing broker state."""
    opened = position.get("opened", -1)
    post_entry = [c for c in candles if c[0] >= opened]
    if len(post_entry) < MIN_CANDLES:
        return {"should_exit": False, "reason": "Yetersiz pozisyon-sonrasi veri",
                "votes": 0, "signals": []}

    closes = [c[4] for c in post_entry]
    if any(value <= 0 for value in closes):
        return {"should_exit": False, "reason": "Gecersiz fiyat verisi",
                "votes": 0, "signals": []}

    fast = strategy.ema(closes, 9)
    slow = strategy.ema(closes, 21)
    momentum_broken = fast < slow and closes[-1] < slow

    rsi_now = strategy.rsi(closes)
    rsi_previous = strategy.rsi(closes[:-1])
    rsi_weak = rsi_now < 48.0 and rsi_now <= rsi_previous

    recent = post_entry[-15:]
    volatility = strategy.atr(recent)
    last = post_entry[-1]
    _, opening, high, low, close = last
    candle_range = max(high - low, 1e-12)
    bearish_impulse = (
        close < opening
        and (opening - close) / candle_range >= 0.55
        and (close - low) / candle_range <= 0.30
        and volatility > 0
        and candle_range >= 1.2 * volatility
    )

    signals = []
    if momentum_broken:
        signals.append("EMA9_EMA21_MOMENTUM_BOZULDU")
    if rsi_weak:
        signals.append("RSI_ZAYIFLADI")
    if bearish_impulse:
        signals.append("SERT_SATICILI_MUM")

    entry = position.get("entry", 0.0)
    stop = position.get("stop", 0.0)
    risk_unit = entry - stop
    price = close if current_price is None else current_price
    adverse_r = (entry - price) / risk_unit if risk_unit > 0 else 0.0
    votes = len(signals)
    triggered = votes >= 3 or (votes >= 2 and adverse_r >= LOSS_TRIGGER_R)

    return {
        "should_exit": triggered,
        "reason": "ONLEYICI_STOP" if triggered else "TEHLIKE_ESIGI_ASILMADI",
        "votes": votes,
        "signals": signals,
        "adverse_r": round(adverse_r, 4),
        "price": price,
    }
