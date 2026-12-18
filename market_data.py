"""Fiyat verisi: kripto icin ccxt (Binance), hisse ve forex icin yfinance."""
import logging
import math
import time
from datetime import datetime
from zoneinfo import ZoneInfo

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


def _aggregate(start, rows):
    return (start, rows[0][1], max(row[2] for row in rows),
            min(row[3] for row in rows), rows[-1][4])


def _resample_continuous(candles, hours, seconds):
    """Require a complete, consecutive set of hourly bars in each UTC bucket."""
    groups = {}
    for row in candles:
        start = row[0] - row[0] % seconds
        groups.setdefault(start, []).append(row)

    out = []
    for start, rows in sorted(groups.items()):
        rows = sorted(rows)
        expected = [start + i * 3600 for i in range(hours)]
        if [row[0] for row in rows] != expected:
            continue
        out.append(_aggregate(start, rows))
    return out


def _resample_stock_sessions(candles, hours):
    """Build full N-hour blocks within each New York trading session.

    US stocks do not trade 24/7. UTC-aligned buckets create partial candles
    around the regular-session open/close and distort ATR. Group by local
    exchange date, then retain only complete consecutive hourly blocks.
    """
    zone = ZoneInfo("America/New_York")
    sessions = {}
    for row in candles:
        session_date = datetime.fromtimestamp(row[0], zone).date()
        sessions.setdefault(session_date, []).append(row)

    out = []
    for _, rows in sorted(sessions.items()):
        rows = sorted(rows)
        run = []
        runs = []
        for row in rows:
            if run and row[0] != run[-1][0] + 3600:
                runs.append(run)
                run = []
            run.append(row)
        if run:
            runs.append(run)

        for contiguous in runs:
            # Incomplete tails (normally the final 3 bars of a 6.5-hour
            # US session) are deliberately discarded, never promoted to 4h.
            for offset in range(0, len(contiguous) - hours + 1, hours):
                block = contiguous[offset:offset + hours]
                if len(block) == hours:
                    out.append(_aggregate(block[0][0], block))
    return sorted(out)


def resample(candles, seconds, market=None):
    """Aggregate complete hourly bars without manufacturing partial candles."""
    if seconds == 3600:
        return list(candles)
    if seconds < 3600 or seconds % 3600:
        raise ValueError("seconds, 3600'un pozitif kati olmalidir")
    if not candles:
        return []

    hours = seconds // 3600
    if market == "stock":
        return _resample_stock_sessions(candles, hours)
    return _resample_continuous(candles, hours, seconds)


def demo(seed, count=1500, now=None):
    """Internetsiz deneme icin SAHTE veri."""
    import random
    import time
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
