"""SNIPER GUARD: trade-entry sentinels. Paper-only decision filter."""
import strategy

# Conservative volatility ceilings as fractions of price, used as safety filters.
MAX_ATR_FRACTION = {
    "crypto": 0.06,
    "yahoo": 0.06,
    "stock": 0.04,
    "forex": 0.015,
}

# Holdout diagnostics showed repeated entries near RSI 65-70 and far above
# EMA200. Reject late/chased entries instead of treating a strong trend as
# permission to buy at any distance from fair trend value.
MAX_ENTRY_RSI = 63.0
MAX_EMA200_EXTENSION_PCT = {
    "crypto": 12.0,
    "yahoo": 12.0,
    "stock": 10.0,
    "forex": 2.5,
}


def review(candles, market, cfg, selected_signal=None):
    """Return an auditable approval/veto. Never creates or sends orders."""
    if len(candles) < 220:
        return {"approved": False, "reason": "Yeterli kapanmis mum yok", "votes": 0}

    close = candles[-1][4]
    if close <= 0:
        return {"approved": False, "reason": "Gecersiz son fiyat", "votes": 0}

    signals = {name: strategy.analyze(candles, name) for name in strategy.NAMES}
    strategy_actions = {name: signal["action"] for name, signal in signals.items()}
    votes = [name for name, signal in signals.items() if signal["action"] == "BUY"]
    if selected_signal is not None and selected_signal.get("action") != "BUY":
        return {"approved": False, "reason": "Ana strateji AL demiyor", "votes": len(votes),
                "voters": votes, "strategy_actions": strategy_actions}

    closes = [c[4] for c in candles[-400:]]
    long_trend = strategy.ema(closes, 200)
    # Compare EMA200 values from the same continuously seeded series.
    # A price merely sitting above a falling EMA200 is not a confirmed uptrend.
    if len(closes) < 220:
        return {"approved": False, "reason": "EMA200 egimi icin yeterli veri yok",
                "votes": len(votes), "voters": votes,
                "strategy_actions": strategy_actions}
    previous_long_trend = strategy.ema(closes[:-20], 200)
    slope_pct = (long_trend / previous_long_trend - 1.0) * 100 if previous_long_trend > 0 else 0.0
    if close <= long_trend or long_trend <= previous_long_trend:
        return {"approved": False,
                "reason": "EMA200 yukari egimli degil veya fiyat uzun trendin altinda",
                "votes": len(votes), "voters": votes,
                "strategy_actions": strategy_actions,
                "ema200_slope_pct": round(slope_pct, 6)}

    strength = strategy.rsi(closes)
    if strength > MAX_ENTRY_RSI:
        return {
            "approved": False,
            "reason": f"Gec giris filtresi: RSI cok yuksek ({strength:.1f} > {MAX_ENTRY_RSI:.1f})",
            "votes": len(votes), "voters": votes,
            "strategy_actions": strategy_actions,
            "rsi": round(strength, 4),
        }

    extension_pct = (close / long_trend - 1.0) * 100.0
    extension_limit = MAX_EMA200_EXTENSION_PCT.get(market, 10.0)
    if extension_pct > extension_limit:
        return {
            "approved": False,
            "reason": (f"Gec giris filtresi: fiyat EMA200'den %{extension_pct:.2f} "
                       f"uzakta (limit %{extension_limit:.2f})"),
            "votes": len(votes), "voters": votes,
            "strategy_actions": strategy_actions,
            "ema200_extension_pct": round(extension_pct, 4),
        }

    # EMA and trend share the same EMA20/EMA50/RSI inputs; counting both
    # as independent confirmations creates false consensus. Require a
    # structural breakout vote plus at least one trend/momentum vote.
    has_breakout = "breakout" in votes
    has_trend_confirmation = any(name in votes for name in ("ema", "trend"))
    if not (has_breakout and has_trend_confirmation):
        return {
            "approved": False,
            "reason": "Bagimsiz teyit yok: breakout + EMA/trend onayi gerekli",
            "votes": len(votes),
            "voters": votes,
            "strategy_actions": strategy_actions,
            "independent_confirmations": int(has_breakout) + int(has_trend_confirmation),
        }

    signal = selected_signal or signals[cfg.strategy]
    atr_fraction = signal.get("atr", 0.0) / close
    ceiling = MAX_ATR_FRACTION.get(market, 0.04)
    if atr_fraction <= 0 or atr_fraction > ceiling:
        return {
            "approved": False,
            "reason": f"Volatilite limiti disinda ({atr_fraction:.2%}, limit {ceiling:.2%})",
            "votes": len(votes),
            "voters": votes,
            "strategy_actions": strategy_actions,
        }

    return {
        "approved": True,
        "reason": "Breakout + EMA/trend bagimsiz teyidi + yukari egimli EMA200 + RSI/uzama/volatilite filtreleri",
        "votes": len(votes),
        "voters": votes,
        "strategy_actions": strategy_actions,
        "independent_confirmations": 2,
        "atr_fraction": round(atr_fraction, 6),
        "ema200_slope_pct": round(slope_pct, 6),
        "ema200_extension_pct": round(extension_pct, 4),
        "rsi": round(strength, 4),
    }
