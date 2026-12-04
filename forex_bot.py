
"""
MultiTrader AI - Forex Bot
Forex piyasasi icin sinyal analiz robotu.
"""

from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData


class ForexBot:

    def __init__(self, starting_balance=1000):
        self.finder = Finder(min_score=60)
        self.risk_manager = RiskManager(
            risk_per_trade=0.01,
            max_daily_loss=0.03,
            max_open_trades=3
        )

        self.risk_manager.set_balance(starting_balance)
        self.market_data = MarketData()

        self.forex_pairs = [
            "EURUSD=X",
            "GBPUSD=X",
            "JPY=X",
            "AUDUSD=X",
            "CHF=X"
        ]

    def scan_pair(self, symbol):

        prices = self.market_data.get_forex_prices(
            symbol=symbol,
            period="5d",
            interval="1h"
        )

        if not prices:
            return None

        signal = self.finder.analyze_market(symbol, prices)

        if signal is None:
            return None

        entry_price = signal["price"]

        # Ornek %1 stop mesafesi.
        if signal["signal"] == "BUY":
            stop_loss = entry_price * 0.99
        else:
            stop_loss = entry_price * 1.01

        position_size = self.risk_manager.calculate_position_size(
            self.risk_manager.current_balance,
            entry_price,
            stop_loss
        )

        return {
            "market": "FOREX",
            "symbol": symbol,
            "signal": signal["signal"],
            "entry_price": entry_price,
            "stop_loss": round(stop_loss, 6),
            "position_size": position_size,
            "score": signal["score"],
            "approved": self.risk_manager.can_open_trade()
        }

    def scan_all(self):

        results = []

        for pair in self.forex_pairs:

            result = self.scan_pair(pair)

            if result and result["approved"]:
                results.append(result)

        return results


if __name__ == "__main__":

    bot = ForexBot(starting_balance=1000)

    print("FOREX BOT")
    print(bot.scan_all())
  
