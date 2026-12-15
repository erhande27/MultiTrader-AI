import unittest
from unittest.mock import patch

import market_data


class FakeExchange:
    def __init__(self):
        self.calls = []

    def fetch_ohlcv(self, symbol, timeframe, limit):
        self.calls.append((symbol, timeframe, limit))
        return [[1750000000000, 100.0, 105.0, 98.0, 103.0, 12.0]]


class CryptoQuoteSourceTests(unittest.TestCase):
    def test_crypto_stop_quote_uses_exchange_one_minute_ohlcv(self):
        exchange = FakeExchange()
        with patch.object(market_data, "_exchange", exchange):
            quote = market_data.fetch_quote("crypto", "BTC/USDT")

        self.assertEqual(exchange.calls, [("BTC/USDT", "1m", 2)])
        self.assertEqual(quote, {
            "timestamp": 1750000000,
            "open": 100.0,
            "high": 105.0,
            "low": 98.0,
            "price": 103.0,
        })

    def test_configured_yahoo_crypto_symbols_are_routed_to_binance(self):
        exchange = FakeExchange()
        with patch.object(market_data, "_exchange", exchange):
            for symbol, expected in (
                ("BTC-USD", "BTC/USDT"),
                ("ETH-USD", "ETH/USDT"),
                ("SOL-USD", "SOL/USDT"),
            ):
                self.assertIsNotNone(market_data.fetch_quote("yahoo", symbol))
        self.assertEqual(exchange.calls, [
            ("BTC/USDT", "1m", 2),
            ("ETH/USDT", "1m", 2),
            ("SOL/USDT", "1m", 2),
        ])

    def test_configured_crypto_quote_failure_returns_none_without_yahoo_fallback(self):
        class BrokenExchange:
            def fetch_ohlcv(self, *args, **kwargs):
                raise RuntimeError("exchange unavailable")

        with patch.object(market_data, "_exchange", BrokenExchange()), \
             patch.dict("sys.modules", {"yfinance": None}):
            quote = market_data.fetch_quote("yahoo", "BTC-USD")

        self.assertIsNone(quote)


if __name__ == "__main__":
    unittest.main()
