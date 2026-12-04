
"""
MultiTrader AI - Market Data
Forex, Crypto ve Borsa fiyat verilerini toplar.
"""

import logging
import math

logger = logging.getLogger(__name__)


class MarketData:

    def __init__(self):
        self.crypto_exchange = None

    @staticmethod
    def validate_prices(prices):
        if prices is None:
            return []

        valid_prices = []

        for price in prices:
            try:
                value = float(price)

                if math.isfinite(value) and value > 0:
                    valid_prices.append(value)

            except (TypeError, ValueError):
                continue

        return valid_prices

    def get_crypto_prices(
        self,
        symbol="BTC/USDT",
        timeframe="1h",
        limit=100
    ):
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

            prices = [
                candle[4]
                for candle in candles
                if len(candle) >= 5
            ]

            return self.validate_prices(prices)

        except Exception as error:
            logger.error("Crypto data error: %s", error)
            return []

    def get_stock_prices(
        self,
        symbol="AAPL",
        period="5d",
        interval="1h"
    ):
        try:
            import yfinance as yf

            stock = yf.Ticker(symbol)

            data = stock.history(
                period=period,
                interval=interval,
                auto_adjust=True
            )

            if data.empty:
                logger.warning("No stock data for %s", symbol)
                return []

            prices = data["Close"].dropna().tolist()

            return self.validate_prices(prices)

        except Exception as error:
            logger.error("Stock data error: %s", error)
            return []

    def get_forex_prices(
        self,
        symbol="EURUSD=X",
        period="5d",
        interval="1h"
    ):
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

    logging.basicConfig(level=logging.INFO)

    market = MarketData()

    print("CRYPTO:", market.get_crypto_prices())
    print("STOCKS:", market.get_stock_prices())
    print("FOREX:", market.get_forex_prices())
    
