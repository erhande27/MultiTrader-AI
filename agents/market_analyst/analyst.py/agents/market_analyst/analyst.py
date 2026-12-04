
from statistics import mean
from agents.decision_log import record_decision


class MarketAnalyst:

    def calculate_ema(self, prices, period):
        if len(prices) < period:
            return None

        multiplier = 2 / (period + 1)
        ema = mean(prices[:period])

        for price in prices[period:]:
            ema = (price * multiplier) + (
                ema * (1 - multiplier)
            )

        return round(ema, 6)

    def calculate_rsi(self, prices, period=14):
        if len(prices) <= period:
            return None

        changes = [
            prices[i] - prices[i - 1]
            for i in range(1, len(prices))
        ]

        gains = [max(change, 0) for change in changes]
        losses = [max(-change, 0) for change in changes]

        avg_gain = mean(gains[-period:])
        avg_loss = mean(losses[-period:])

        if avg_loss == 0:
            return 100.0

        rs = avg_gain / avg_loss
        return round(100 - (100 / (1 + rs)), 2)

    def analyze(self, market, symbol, prices):

        if market not in ["Forex", "Crypto", "Stocks"]:
            raise ValueError("Unsupported market")

        if len(prices) < 50:
            raise ValueError("At least 50 prices required")

        if any(
            not isinstance(p, (int, float))
            or isinstance(p, bool)
            or p <= 0
            for p in prices
        ):
            raise ValueError("Invalid price data")

        ema20 = self.calculate_ema(prices, 20)
        ema50 = self.calculate_ema(prices, 50)
        rsi = self.calculate_rsi(prices)

        if ema20 > ema50:
            trend = "UPTREND"
        elif ema20 < ema50:
            trend = "DOWNTREND"
        else:
            trend = "SIDEWAYS"

        signal = "NEUTRAL"

        if trend == "UPTREND" and rsi is not None and 50 < rsi < 70:
            signal = "POTENTIAL_BUY"

        elif trend == "DOWNTREND" and rsi is not None and 30 < rsi < 50:
            signal = "POTENTIAL_SELL"

        result = {
            "market": market,
            "symbol": symbol,
            "last_price": prices[-1],
            "ema20": ema20,
            "ema50": ema50,
            "rsi14": rsi,
            "trend": trend,
            "signal": signal,
            "execution_allowed": False
        }

        record_decision(
            "Market Analyst",
            signal,
            result
        )

        return result
