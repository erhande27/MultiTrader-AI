
"""
MultiTrader AI - Crypto Bot
Kripto para piyasasi analiz robotu.
"""

from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData


class CryptoBot:

    def __init__(self, starting_balance=1000):

        self.finder = Finder(min_score=60)

        self.risk_manager = RiskManager(
            risk_per_trade=0.01,
            max_daily_loss=0.03,
            max_open_trades=3
        )

        self.risk_manager.set_balance(starting_balance)

        self.market_data = MarketData()

        self.crypto_pairs = [
            "BTC/USDT",
            "ETH/USDT",
            "BNB/USDT",
            "SOL/USDT",
            "XRP/USDT",
            "ADA/USDT",
            "DOGE/USDT",
            "LINK/USDT"
        ]

    def scan_pair(self, symbol):

        prices = self.market_data.get_crypto_prices(
            symbol=symbol,
            timeframe="1h",
            limit=100
        )

        if not prices:
            return None

        signal = self.finder.analyze_market(
            symbol,
            prices
        )

        if signal is None:
            return None

        entry_price = signal["price"]

        if signal["signal"] == "BUY":
            stop_loss = entry_price * 0.98
        else:
            stop_loss = entry_price * 1.02

        position_size = self.risk_manager.calculate_position_size(
            self.risk_manager.current_balance,
            entry_price,
            stop_loss
        )

        return {
            "market": "CRYPTO",
            "symbol": symbol,
            "signal": signal["signal"],
            "entry_price": entry_price,
            "stop_loss": round(stop_loss, 8),
            "position_size": position_size,
            "score": signal["score"],
            "approved": self.risk_manager.can_open_trade()
        }

    def scan_all(self):

        results = []

        for symbol in self.crypto_pairs:

            result = self.scan_pair(symbol)

            if result and result["approved"]:
                results.append(result)

        return results


if __name__ == "__main__":

    bot = CryptoBot(starting_balance=1000)

    print("CRYPTO BOT")
    print(bot.scan_all())
  
