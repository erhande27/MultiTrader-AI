
"""
MultiTrader AI - Forex Bot
Forex piyasasi icin sinyal analiz robotu.
"""

from config import CONFIG
from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData


class ForexBot:

    def __init__(self, starting_balance=None):

        if starting_balance is None:
            starting_balance = CONFIG.starting_capital

        self.finder = Finder(min_score=60)

        self.risk_manager = RiskManager(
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

        if "Forex" not in CONFIG.supported_markets:
            return None

        prices = self.market_data.get_forex_prices(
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
            entry_price * 0.99
            if direction == "BUY"
            else entry_price * 1.01
        )

        position_size = self.risk_manager.calculate_position_size(
            self.risk_manager.current_balance,
            entry_price,
            stop_loss
        )

        return {
            "market": "FOREX",
            "symbol": symbol,
            "signal": direction,
            "entry_price": entry_price,
            "stop_loss": round(stop_loss, 6),
            "position_size": position_size,
            "score": signal.get("score", 0),
            "approved": (
                CONFIG.trading_mode == "PAPER"
                and not CONFIG.emergency_stop
                and self.risk_manager.can_open_trade()
            )
        }

    def scan_all(self):

        results = []

        for pair in self.forex_pairs:

            result = self.scan_pair(pair)

            if result and result["approved"]:
                results.append(result)

        return sorted(
            results,
            key=lambda item: item["score"],
            reverse=True
        )


if __name__ == "__main__":

    bot = ForexBot()

    print("MULTITRADER AI - FOREX BOT")
    print(bot.scan_all())
    
