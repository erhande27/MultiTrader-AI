
"""
MultiTrader AI - AI Brain
Tum uzman robotlari merkezi olarak koordine eder.
"""

import logging

from config import CONFIG
from risk_manager import RiskManager

from forex_bot import ForexBot
from crypto_bot import CryptoBot
from stock_bot import StockBot

logger = logging.getLogger(__name__)


class AIBrain:

    def __init__(self, starting_balance=None):

        if starting_balance is None:
            starting_balance = CONFIG.starting_capital

        self.starting_balance = starting_balance

        # Merkezi risk yoneticisi
        self.risk_manager = RiskManager(
            max_open_trades=3
        )

        self.risk_manager.set_balance(starting_balance)

        # Uzman robotlar
        self.forex_bot = ForexBot(starting_balance)
        self.crypto_bot = CryptoBot(starting_balance)
        self.stock_bot = StockBot(starting_balance)

        # Tum robotlar ayni risk yoneticisini kullanir
        self.forex_bot.risk_manager = self.risk_manager
        self.crypto_bot.risk_manager = self.risk_manager
        self.stock_bot.risk_manager = self.risk_manager

        self.last_signals = []

    def collect_signals(self):

        if CONFIG.emergency_stop:
            logger.warning("ACIL DURDURMA AKTIF")
            return []

        if CONFIG.trading_mode != "PAPER":
            logger.warning("PAPER modu aktif degil")
            return []

        all_signals = []

        bots = [
            ("FOREX", self.forex_bot),
            ("CRYPTO", self.crypto_bot),
            ("STOCKS", self.stock_bot)
        ]

        for market_name, bot in bots:

            try:
                signals = bot.scan_all()

                for signal in signals:

                    signal["market"] = market_name
                    all_signals.append(signal)

            except Exception:

                logger.exception(
                    "%s robotunda tarama hatasi",
                    market_name
                )

        return all_signals

    def evaluate_opportunities(self):

        signals = self.collect_signals()

        approved = [
            signal for signal in signals
            if signal.get("approved") is True
            and signal.get("score", 0) >= 60
        ]

        approved.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        self.last_signals = approved

        return approved

    def get_best_opportunity(self):

        opportunities = self.evaluate_opportunities()

        if not opportunities:
            return None

        return opportunities[0]

    def get_report(self):

        opportunities = self.evaluate_opportunities()

        return {
            "system": "MultiTrader AI",
            "mode": CONFIG.trading_mode,
            "starting_balance": self.starting_balance,
            "total_opportunities": len(opportunities),
            "best_opportunity": (
                opportunities[0]
                if opportunities else None
            ),
            "all_opportunities": opportunities,
            "risk_status": self.risk_manager.get_status(),
            "emergency_stop": CONFIG.emergency_stop,
            "real_orders_enabled": False
        }


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    brain = AIBrain()

    report = brain.get_report()

    print("\nMULTITRADER AI - CENTRAL BRAIN")
    print("=" * 45)

    print("Bulunan firsat:", report["total_opportunities"])

    print("En iyi firsat:")
    print(report["best_opportunity"])

    print("Risk durumu:")
    print(report["risk_status"])

    print("Gercek emir:", report["real_orders_enabled"])
    
