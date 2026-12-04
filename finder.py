
"""
MultiTrader AI - Finder Module
Piyasaları analiz eder ve işlem fırsatlarını belirler.
"""

import logging
import math
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class Finder:

    def __init__(self, min_score=60):
        self.min_score = min_score
        self.markets = ["forex", "crypto", "stocks"]

    def analyze_market(self, symbol, prices):

        if not prices or len(prices) < 20:
            return None

        try:
            values = [float(price) for price in prices]

            if not all(
                math.isfinite(price) and price > 0
                for price in values
            ):
                return None

        except (TypeError, ValueError):
            return None

        current_price = values[-1]

        previous_price = values[-6] if len(values) >= 6 else values[-2]

        if previous_price <= 0:
            return None

        change = (
            (current_price - previous_price)
            / previous_price
        ) * 100

        average = sum(values[-20:]) / 20

        if average <= 0:
            return None

        distance = (
            (current_price - average) / average
        ) * 100

        if current_price > average and change > 0:
            signal = "BUY"

        elif current_price < average and change < 0:
            signal = "SELL"

        else:
            signal = "HOLD"

        momentum_score = min(abs(change) * 8, 25)
        trend_score = min(abs(distance) * 5, 25)

        score = min(
            100,
            int(50 + momentum_score + trend_score)
        )

        if signal == "HOLD" or score < self.min_score:
            return None

        return {
            "symbol": symbol,
            "signal": signal,
            "price": current_price,
            "change_percent": round(change, 4),
            "score": score,
            "market_average": round(average, 6),
            "trend_distance": round(distance, 4),
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        }

    def scan(self, market_data):

        opportunities = []

        if not isinstance(market_data, dict):
            return opportunities

        for symbol, prices in market_data.items():

            try:
                result = self.analyze_market(
                    symbol,
                    prices
                )

                if result:
                    opportunities.append(result)

            except Exception as error:
                logger.warning(
                    "Analysis error for %s: %s",
                    symbol,
                    error
                )

        opportunities.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return opportunities


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    finder = Finder(min_score=60)

    test_data = {
        "BTC/USDT": [
            100, 101, 102, 103, 104,
            105, 106, 107, 108, 109,
            110, 111, 112, 113, 114,
            115, 116, 117, 118, 120
        ]
    }

    print("MULTITRADER AI - FINDER")
    print(finder.scan(test_data))
    
