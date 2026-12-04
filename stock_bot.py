
"""
MultiTrader AI - Stock Bot
Hisse senedi piyasasi analiz robotu.
"""

from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData


class StockBot:

    def __init__(self, starting_balance=1000):

        self.finder = Finder(min_score=60)

        self.risk_manager = RiskManager(
            risk_per_trade=0.01,
            max_daily_loss=0.03,
            max_open_trades=3
        )

        self.risk_manager.set_balance(starting_balance)

        self.market_data = MarketData()

        self.stocks = [
            "AAPL",
            "MSFT",
            "GOOGL",
            "AMZN",
            "NVDA",
            "TSLA",
            "META",
            "AMD"
        ]

    def scan_stock(self, symbol):

        prices = self.market_data.get_stock_prices(
            symbol=symbol,
            period="5d",
            interval="1h"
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

        stop_loss = (
            entry_price * 0.98
            if signal["signal"] == "BUY"
            else entry_price * 1.02
        )

        position_size = self.risk_manager.calculate_position_size(
            self.risk_manager.current_balance,
            entry_price,
            stop_loss
        )

        return {
            "market": "STOCKS",
            "symbol": symbol,
            "signal": signal["signal"],
            "entry_price": entry_price,
            "stop_loss": round(stop_loss, 4),
            "position_size": position_size,
            "score": signal["score"],
            "approved": self.risk_manager.can_open_trade()
        }

    def scan_all(self):

        results = []

        for symbol in self.stocks:

            result = self.scan_stock(symbol)

            if result and result["approved"]:
                results.append(result)

        return sorted(
            results,
            key=lambda item: item["score"],
            reverse=True
        )


if __name__ == "__main__":

    bot = StockBot(starting_balance=1000)

    print("STOCK BOT")
    print(bot.scan_all())
  
