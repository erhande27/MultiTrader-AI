import unittest
from market_diagnostics import asset_class


class MarketDiagnosticsTests(unittest.TestCase):
    def test_yahoo_usd_pairs_are_crypto_not_stocks(self):
        self.assertEqual(asset_class("yahoo", "BTC-USD"), "crypto")
        self.assertEqual(asset_class("yahoo", "ETH-USD"), "crypto")

    def test_stock_and_forex_classes_are_preserved(self):
        self.assertEqual(asset_class("stock", "AAPL"), "stocks")
        self.assertEqual(asset_class("forex", "EURUSD=X"), "forex")

    def test_native_crypto_provider_is_crypto(self):
        self.assertEqual(asset_class("crypto", "BTC/USDT"), "crypto")


if __name__ == "__main__":
    unittest.main()
