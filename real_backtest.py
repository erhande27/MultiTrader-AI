"""Gercek Yahoo Finance verisiyle out-of-sample strateji testi."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import market_data
import research

SYMBOLS = (("yahoo", "BTC-USD"), ("stock", "AAPL"), ("forex", "EURUSD=X"))


def load(item):
    market, symbol = item
    candles = market_data.fetch(market, symbol, 20000)
    return symbol, market, candles


def main():
    data = {}
    print("KAYNAK: Yahoo Finance; 1 saatlik gercek OHLC mumlari")
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(load, item) for item in SYMBOLS]
        for future in as_completed(futures):
            symbol, market, candles = future.result()
            if len(candles) > 2000:
                data[symbol] = (market, candles)
                start = datetime.fromtimestamp(candles[0][0], timezone.utc).date()
                end = datetime.fromtimestamp(candles[-1][0], timezone.utc).date()
                print(f"{symbol}: {len(candles)} mum, {start} - {end}")
            else:
                print(f"{symbol}: YETERSIZ VERI ({len(candles)} mum)")
    if len(data) < 2:
        raise SystemExit("En az iki sembolde yeterli gercek veri yok; sonuc uretilmedi.")
    print(research.report(data))


if __name__ == "__main__":
    main()
