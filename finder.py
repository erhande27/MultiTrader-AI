
"""
MultiTrader AI - Finder Module
Piyasaları tarar ve işlem fırsatlarını belirler.
"""

import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class Finder:
    def __init__(self, min_score=60):
        self.min_score = min_score
        self.markets = ["forex", "crypto", "stocks"]

    def analyze_market(self, symbol, prices):
        if not prices or len(prices) < 20:
            return None

        current_price = prices[-1]
        previous_price = prices[-2]

        if current_price <= 0 or previous_price <= 0:
            return None

        change = ((current_price - previous_price) / previous_price) * 100

        average = sum(prices[-20:]) / 20

        if current_price > average and change > 0:
            signal = "BUY"
        elif current_price < average and change < 0:
            signal = "SELL"
        else:
            signal = "HOLD"

        score = min(100, int(abs(change) * 20 + 50))

        if signal == "HOLD" or score < self.min_score:
            return None

        return {
            "symbol": symbol,
            "signal": signal,
            "price": current_price,
            "change_percent": round(change, 4),
            "score": score,
            "market_average": round(average, 6),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    def scan(self, market_data):
        opportunities = []

        for symbol, prices in market_data.items():
            try:
                result = self.analyze_market(symbol, prices)

                if result:
                    opportunities.append(result)

            except (TypeError, ValueError, ZeroDivisionError) as error:
                logger.warning("Analysis error for %s: %s", symbol, error)

        opportunities.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return opportunities


if __name__ == "__main__":
    finder = Finder()

    test_data = {
        "BTC/USDT": [
            100, 101, 102, 103, 104,
            105, 106, 107, 108, 109,
            110, 111, 112, 113, 114,
            115, 116, 117, 118, 120
        ]
    }

    print(finder.scan(test_data))
  
