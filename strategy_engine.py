
"""
MultiTrader AI - Strategy Engine
Piyasa verilerini analiz eder ve işlem sinyallerini değerlendirir.
"""

import logging

from finder import Finder
from risk_manager import RiskManager
from market_data import MarketData

logger = logging.getLogger(__name__)


class StrategyEngine:

    def __init__(self, starting_balance=1000):
        self.finder = Finder(min_score=60)
        self.risk_manager = RiskManager(
            risk_per_trade=0.01,
            max_daily_loss=0.03,
            max_open_trades=3
        )

        self.market_data = MarketData()

        self.risk_manager.set_balance(starting_balance)

        self.symbols = {
            "BTC/USDT": "crypto",
            "AAPL": "stocks",
            "EURUSD=X": "forex"
        }

    def collect_market_data(self):
        market_data = {}

        for symbol, market_type in self.symbols.items():

            try:
                if market_type == "crypto":
                    prices = self.market_data.get_crypto_prices(
                        symbol=symbol
                    )

                elif market_type == "stocks":
                    prices = self.market_data.get_stock_prices(
                        symbol=symbol
                    )

                elif market_type == "forex":
                    prices = self.market_data.get_forex_prices(
                        symbol=symbol
                    )

                else:
                    prices = []

                if prices:
                    market_data[symbol] = prices

            except Exception as error:
                logger.error(
                    "Data collection failed for %s: %s",
                    symbol,
                    error
                )

        return market_data

    def analyze(self):

        market_data = self.collect_market_data()

        opportunities = self.finder.scan(market_data)

        approved_signals = []

        for opportunity in opportunities:

            if not self.risk_manager.can_open_trade():
                break

            approved_signals.append(opportunity)

        return {
            "market_data_count": len(market_data),
            "opportunity_count": len(opportunities),
            "approved_signals": approved_signals,
            "risk_status": self.risk_manager.get_status()
        }

    def get_report(self):

        results = self.analyze()

        return {
            "engine": "MultiTrader AI",
            "status": "ANALYSIS_COMPLETED",
            "results": results
        }


if __name__ == "__main__":

    engine = StrategyEngine(starting_balance=1000)

    report = engine.get_report()

    print(report)
  
