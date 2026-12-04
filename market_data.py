
"""
MultiTrader AI - Market Data
Forex, Crypto ve Borsa fiyat verilerini toplar.
"""

import logging

logger = logging.getLogger(__name__)


class MarketData:

    def __init__(self):
        self.crypto_exchange = None

    def get_crypto_prices(self, symbol="BTC/USDT", timeframe="1h", limit=100):
        try:
            import ccxt

            if self.crypto_exchange is None:
                self.crypto_exchange = ccxt.binance({
                    "enableRateLimit": True
                })

            candles = self.crypto_exchange.fetch_ohlcv(
                symbol,
                timeframe=timeframe,
                limit=limit
            )

            return [float(candle[4]) for candle in candles]

        except Exception as error:
            logger.error("Crypto data error: %s", error)
            return []

    def get_stock_prices(self, symbol="AAPL", period="5d", interval="1h"):
        try:
            import yfinance as yf

            stock = yf.Ticker(symbol)
            data = stock.history(
                period=period,
                interval=interval
            )

            if data.empty:
                return []

            return [float(price) for price in data["Close"].dropna()]

        except Exception as error:
            logger.error("Stock data error: %s", error)
            return []

    def get_forex_prices(self, symbol="EURUSD=X", period="5d", interval="1h"):
        return self.get_stock_prices(
            symbol=symbol,
            period=period,
            interval=interval
        )

    def get_all_prices(self):
        return {
            "crypto": self.get_crypto_prices(),
            "stocks": self.get_stock_prices(),
            "forex": self.get_forex_prices()
        }


if __name__ == "__main__":
    market = MarketData()

    print("Kripto:", market.get_crypto_prices())
    print("Borsa:", market.get_stock_prices())
    print("Forex:", market.get_forex_prices())
  
