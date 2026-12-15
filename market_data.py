"""Fiyat verisi: kripto icin ccxt (Binance), hisse ve forex icin yfinance."""
import logging
import math
import time

log = logging.getLogger(__name__)
_exchange = None


def clean(rows):
    out = []
    for row in rows:
        t, o, h, l, c = (float(x) for x in row[:5])
        if all(math.isfinite(x) and x > 0 for x in (t, o, h, l, c)) and l <= min(o, c) and h >= max(o, c):
            out.append((int(t), o, h, l, c))
    return sorted(out)


def closed_candles(rows, now=None, interval_seconds=3600):
    """Keep only candles whose full interval has elapsed."""
    now = time.time() if now is None else now
    return [row for row in rows if row[0] + interval_seconds <= now]


def fetch_quote(market, symbol):
    """Fetch the newest one-minute OHLC quote for independent stop monitoring.

    A missing/stale quote is not replaced with an hourly close. The watcher
    rejects it and blocks new entries until fresh monitoring resumes.
    """
    global _exchange
    try:
        # CONFIG still labels Yahoo historical symbols as "yahoo" (BTC-USD,
        # ETH-USD, SOL-USD). Route those configured crypto assets to Binance too;
        # otherwise the exchange branch is silently bypassed in production.
        crypto_symbols = {"BTC-USD": "BTC/USDT", "ETH-USD": "ETH/USDT",
                          "SOL-USD": "SOL/USDT"}
        exchange_symbol = crypto_symbols.get(symbol, symbol)
        if market == "crypto" or symbol in crypto_symbols:
            import ccxt
            _exchange = _exchange or ccxt.binance({"enableRateLimit": True})
            rows = _exchange.fetch_ohlcv(exchange_symbol, timeframe="1m", limit=2)
            if not rows:
                return None
            row = rows[-1]
            return {
                "timestamp": int(row[0] / 1000),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "price": float(row[4]),
            }

        import yfinance as yf
        data = yf.Ticker(symbol).history(
            period="1d", interval="1m", auto_adjust=True, prepost=True)
        if data is None or data.empty:
            return None
        row = data.iloc[-1]
        return {
            "timestamp": int(data.index[-1].timestamp()),
            "open": float(row.Open),
            "high": float(row.High),
            "low": float(row.Low),
            "price": float(row.Close),
        }
    except Exception as error:
        log.error("%s anlik fiyat verisi alinamadi: %s", symbol, error)
        return None


def fetch(market, symbol, limit=1000):
    """Hata olursa bos liste doner. Son mum henuz kapanmamis olabilir."""
    global _exchange
    try:
        if market == "crypto":
            import ccxt
            _exchange = _exchange or ccxt.binance({"enableRateLimit": True})
            rows = _exchange.fetch_ohlcv(symbol, timeframe="1h", limit=limit)
            return closed_candles(clean([(r[0] / 1000, *r[1:5]) for r in rows]))
        import yfinance as yf
        data = yf.Ticker(symbol).history(period="730d" if limit > 500 else "60d",
                                         interval="1h", auto_adjust=True)
        return closed_candles(clean([(i.timestamp(), r.Open, r.High, r.Low, r.Close) for i, r in data.iterrows()]))
    except Exception as error:
        log.error("%s verisi alinamadi: %s", symbol, error)
        return []


def resample(candles, seconds, market=None):
    """Aggregate only complete hourly groups; stocks are grouped by session."""
    if seconds == 3600:
        return candles
    if seconds < 3600 or seconds % 3600:
        raise ValueError("seconds, 3600'un pozitif kati olmalidir")
    if not candles:
        return []

    width = seconds // 3600
    out = []

    def aggregate(rows):
        return (rows[0][0], rows[0][1],
                max(row[2] for row in rows),
                min(row[3] for row in rows),
                rows[-1][4])

    if market == "stock":
        sessions, current = [], []
        for row in candles:
            if current and row[0] - current[-1][0] != 3600:
                sessions.append(current)
                current = []
            current.append(row)
        if current:
            sessions.append(current)
        for session in sessions:
            for offset in range(0, len(session) - width + 1, width):
                group = session[offset:offset + width]
                if len(group) == width and all(
                        b[0] - a[0] == 3600 for a, b in zip(group, group[1:])):
                    out.append(aggregate(group))
        return out

    groups = {}
    for row in candles:
        start = row[0] - row[0] % seconds
        groups.setdefault(start, []).append(row)
    for start, rows in sorted(groups.items()):
        if len(rows) != width:
            continue
        if any(b[0] - a[0] != 3600 for a, b in zip(rows, rows[1:])):
            continue
        if rows[0][0] != start:
            continue
        out.append(aggregate(rows))
    return out


def demo(seed, count=1500, now=None):
    """Internetsiz deneme icin SAHTE veri."""
    import random
    rng = random.Random(seed)
    start = int(now or time.time()) // 3600 * 3600 - (count - 1) * 3600
    price, drift, rows = 100.0, 0.0, []
    for i in range(count):
        if i % 100 == 0:
            drift = rng.uniform(-0.0015, 0.0015)
        close = price * (1 + drift + rng.gauss(0, 0.006))
        rows.append((start + i * 3600, price, max(price, close) * 1.002, min(price, close) * 0.998, close))
        price = close
    return rows
