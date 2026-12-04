
from agents.decision_log import record_decision


class OpportunityFinder:

    def find_opportunity(self, market_analysis, news_analysis):

        if not isinstance(market_analysis, dict):
            raise ValueError("Invalid market analysis")

        if not isinstance(news_analysis, dict):
            raise ValueError("Invalid news analysis")

        required_market_fields = [
            "market",
            "symbol",
            "signal",
            "last_price"
        ]

        for field in required_market_fields:
            if field not in market_analysis:
                raise ValueError(
                    f"Missing market field: {field}"
                )

        market = market_analysis["market"]
        signal = market_analysis["signal"]
        sentiment = news_analysis.get(
            "sentiment", "NEUTRAL"
        )

        if market not in ["Forex", "Crypto", "Stocks"]:
            raise ValueError("Unsupported market")

        if news_analysis.get("market") != market:
            raise ValueError("Market mismatch")

        if signal not in [
            "POTENTIAL_BUY",
            "POTENTIAL_SELL"
        ]:
            reason = "No suitable technical signal"

        elif signal == "POTENTIAL_BUY" and sentiment == "NEGATIVE":
            reason = "Negative news conflicts with BUY signal"

        elif signal == "POTENTIAL_SELL" and sentiment == "POSITIVE":
            reason = "Positive news conflicts with SELL signal"

        else:
            reason = "Candidate requires further review"

        eligible = reason == "Candidate requires further review"

        result = {
            "market": market,
            "symbol": market_analysis["symbol"],
            "direction": (
                "BUY" if signal == "POTENTIAL_BUY"
                else "SELL" if signal == "POTENTIAL_SELL"
                else "NONE"
            ),
            "last_price": market_analysis["last_price"],
            "news_sentiment": sentiment,
            "opportunity_found": eligible,
            "status": (
                "CANDIDATE"
                if eligible
                else "REJECTED"
            ),
            "reason": reason,
            "execution_allowed": False
        }

        record_decision(
            "Opportunity Finder",
            result["status"],
            result
        )

        return result
      
