
"""
MultiTrader AI - Market Analysis Agent
Forex, crypto ve stock piyasalari icin analiz ajani.
"""

import math
from statistics import mean


class MarketAnalysisAgent:

    def __init__(self, min_data_points=20):
        self.min_data_points = min_data_points

    def analyze(self, symbol, prices):

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Valid symbol is required.")

        if not isinstance(prices, (list, tuple)):
            raise ValueError("Prices must be a list or tuple.")

        if len(prices) < self.min_data_points:
            return {
                "symbol": symbol,
                "signal": "HOLD",
                "score": 0,
                "reason": "Insufficient market data."
            }

        if any(
            isinstance(price, bool)
            or not isinstance(price, (int, float))
            or not math.isfinite(price)
            or price <= 0
            for price in prices
        ):
            raise ValueError("Invalid price data.")

        short_prices = prices[-10:]
        long_prices = prices[-20:]

        short_average = mean(short_prices)
        long_average = mean(long_prices)

        current_price = prices[-1]

        score = 50
        reasons = []

        # Trend analizi
        if short_average > long_average:
            score += 20
            reasons.append("Positive short-term trend.")

        elif short_average < long_average:
            score -= 20
            reasons.append("Negative short-term trend.")

        # Momentum analizi
        previous_price = prices[-2]

        if current_price > previous_price:
            score += 10
            reasons.append("Positive price momentum.")

        elif current_price < previous_price:
            score -= 10
            reasons.append("Negative price momentum.")

        # Fiyat ve ortalama karsilastirmasi
        if current_price > short_average:
            score += 10
            reasons.append("Price above short-term average.")

        elif current_price < short_average:
            score -= 10
            reasons.append("Price below short-term average.")

        score = max(0, min(100, score))

        if score >= 70:
            signal = "BUY"

        elif score <= 30:
            signal = "SELL"

        else:
            signal = "HOLD"

        return {
            "symbol": symbol,
            "signal": signal,
            "score": score,
            "current_price": current_price,
            "short_average": round(short_average, 6),
            "long_average": round(long_average, 6),
            "reasons": reasons
        }


if __name__ == "__main__":

    prices = [100 + i * 0.5 for i in range(30)]

    agent = MarketAnalysisAgent()

    print(agent.analyze("TEST/USDT", prices))
  
