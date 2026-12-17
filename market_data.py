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


def resample(candles, seconds):
    """Birbirini kesintisiz izleyen saatlik mumlari daha uzun mumlara birlestir.

    Piyasa seanslari UTC saat basina hizali olmak zorunda degildir. Ozellikle
    ABD hisselerinin saatlik mumlari :30 dakikasinda baslayabilir. Bu nedenle
    gruplar epoch/UTC kovalarina degil, kesintisiz saatlik serilerin baslangicina
    gore kurulur. Veri boslugu veya seans arasi kapanisinda grup sifirlanir;
    eksik son grup kullanilmaz.
    """
    if seconds == 3600:
        return candles
    if seconds < 3600 or seconds % 3600:
        raise ValueError("seconds, 3600'un pozitif kati olmalidir")
    if not candles:
        return []

    ordered = sorted(candles, key=lambda row: row[0])
    timestamps = [row[0] for row in ordered]
    if len(timestamps) != len(set(timestamps)):
        # Duplicate hourly bars make OHLC aggregation ambiguous.
        return []

    hours_per_candle = seconds // 3600
    out = []
    run = []

    def flush_run(rows):
        for offset in range(0, len(rows) - hours_per_candle + 1, hours_per_candle):
            group = rows[offset:offset + hours_per_candle]
            if len(group) != hours_per_candle:
                continue
            out.append((group[0][0], group[0][1],
                        max(row[2] for row in group),
                        min(row[3] for row in group),
                        group[-1][4]))

    for row in ordered:
        if run and row[0] != run[-1][0] + 3600:
            flush_run(run)
            run = []
        run.append(row)
    flush_run(run)
    return out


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
