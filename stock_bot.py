
"""
MultiTrader AI - Stock Bot
Hisse senedi analiz robotu.
Risk Manager onayi zorunludur.
"""

from config import CONFIG
from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData


class StockBot:

    def __init__(self, starting_balance=None):

        if starting_balance is None:
            starting_balance = CONFIG.starting_capital

        self.finder = Finder(min_score=60)

        self.risk_manager = RiskManager(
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

        if "Stocks" not in CONFIG.supported_markets:
            return None

        if CONFIG.emergency_stop:
            return None

        if CONFIG.trading_mode != "PAPER":
            return None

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

        if not signal:
            return None

        direction = signal.get("signal")

        if direction not in ("BUY", "SELL"):
            return None

        entry_price = signal.get("price")

        if not isinstance(entry_price, (int, float)):
            return None

        if entry_price <= 0:
            return None

        stop_loss = (
            entry_price * 0.98
            if direction == "BUY"
            else entry_price * 1.02
        )

        if direction == "BUY" and stop_loss >= entry_price:
            return None

        if direction == "SELL" and stop_loss <= entry_price:
            return None

        risk_decision = self.risk_manager.approve_trade(
            entry_price=entry_price,
            stop_loss=stop_loss,
            leverage=1.0,
            data_reliable=True
        )

        if not risk_decision.approved:
            return {
                "market": "STOCKS",
                "symbol": symbol,
                "signal": direction,
                "approved": False,
                "reason": risk_decision.reason
            }

        return {
            "market": "STOCKS",
            "symbol": symbol,
            "signal": direction,
            "entry_price": entry_price,
            "stop_loss": round(stop_loss, 4),
            "position_size": risk_decision.position_size,
            "risk_amount": risk_decision.risk_amount,
            "score": signal.get("score", 0),
            "approved": risk_decision.approved,
            "reason": risk_decision.reason
        }

    def scan_all(self):

        results = []

        if CONFIG.emergency_stop:
            return results

        if CONFIG.trading_mode != "PAPER":
            return results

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

    bot = StockBot()

    print("MULTITRADER AI - STOCK BOT")
    print(bot.scan_all())
    
