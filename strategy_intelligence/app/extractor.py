import re
from hashlib import sha256

INDICATORS = [
    "RSI", "MACD", "EMA", "SMA", "VWAP", "ATR", "Bollinger Bands",
    "Ichimoku", "Fibonacci", "Volume Profile", "Order Block", "Liquidity Sweep",
    "Stochastic", "ADX", "HullMA", "Supertrend"
]
TIMEFRAMES = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1w"]
MARKET_TERMS = {
    "gold": ["XAUUSD", "GOLD", "GC", "ALTIN"],
    "forex": ["EURUSD", "GBPUSD", "USDJPY", "FOREX", "FX"],
    "crypto": ["BTC", "BITCOIN", "ETH", "ETHEREUM", "CRYPTO"],
    "equities": ["STOCK", "SHARES", "NASDAQ", "NYSE", "BIST"],
    "futures": ["FUTURES", "ES", "NQ", "CL", "CONTRACT"]
}

def extract(text: str, declared_market: str = "unknown") -> dict:
    upper = text.upper()
    indicators = sorted({x for x in INDICATORS if x.upper() in upper})
    timeframes = [x for x in TIMEFRAMES if re.search(rf"(?<![A-Z0-9]){re.escape(x.upper())}(?![A-Z0-9])", upper)]
    def has_term(term: str) -> bool:
        # Short futures tickers such as ES/NQ/CL must not match inside ordinary words.
        return bool(re.search(rf"(?<![A-Z0-9]){re.escape(term)}(?![A-Z0-9])", upper))

    instruments = sorted({term for terms in MARKET_TERMS.values() for term in terms if has_term(term)})
    market = declared_market
    if market == "unknown":
        hits = [m for m, terms in MARKET_TERMS.items() if any(has_term(t) for t in terms)]
        market = hits[0] if len(hits) == 1 else "unknown"
    direction = "long" if re.search(r"\b(BUY|LONG|AL[Iİ]Ş)\b", upper) else None
    if re.search(r"\b(SELL|SHORT|SAT[Iİ]Ş)\b", upper):
        direction = "short" if direction is None else "both"
    entry = [s for s in ["breakout", "breakdown", "pullback", "support", "resistance",
                          "order block", "liquidity sweep", "cross"] if s in text.lower()]
    exits = [s for s in ["stop loss", "stop-loss", "atr stop", "take profit",
                          "target", "risk reward", "trailing stop"] if s in text.lower()]
    features = len(indicators) + len(timeframes) + len(entry) + len(exits) + bool(direction)
    confidence = round(min(0.95, 0.2 + 0.08 * features), 2)
    return {
        "name": (f"{market.upper()} strategy: " + (", ".join(entry[:2]) or "unspecified setup")),
        "market": market, "instruments": instruments, "timeframe": timeframes[0] if timeframes else None,
        "direction": direction, "indicators": indicators, "entry_clues": entry,
        "exit_clues": exits, "confidence": confidence
    }

def text_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()
