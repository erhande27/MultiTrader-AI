
"""
MultiTrader AI - Crypto Bot
Kripto para piyasasi analiz robotu.
Risk Manager onayi zorunludur.
"""

from config import CONFIG
from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData


class CryptoBot:

    def __init__(self, starting_balance=None):

        if starting_balance is None:
            starting_balance = CONFIG.starting_capital

        self.finder = Finder(min_score=60)

        self.risk_manager = RiskManager(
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

        if "Crypto" not in CONFIG.supported_markets:
            return None

        if CONFIG.emergency_stop:
            return None

        if CONFIG.trading_mode != "PAPER":
            return None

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
                "market": "CRYPTO",
                "symbol": symbol,
                "signal": direction,
                "approved": False,
                "reason": risk_decision.reason
            }

        return {
            "market": "CRYPTO",
            "symbol": symbol,
            "signal": direction,
            "entry_price": entry_price,
            "stop_loss": round(stop_loss, 8),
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

        for symbol in self.crypto_pairs:

            result = self.scan_pair(symbol)

            if result and result["approved"]:
                results.append(result)

        return sorted(
            results,
            key=lambda item: item["score"],
            reverse=True
        )


if __name__ == "__main__":

    bot = CryptoBot()

    print("MULTITRADER AI - CRYPTO BOT")
    print(bot.scan_all())
    
