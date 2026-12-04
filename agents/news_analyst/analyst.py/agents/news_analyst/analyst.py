
from agents.decision_log import record_decision


class NewsAnalyst:

    KEYWORDS = {
        "positive": [
            "rate cut",
            "interest rate reduction",
            "strong earnings",
            "growth",
            "approval",
            "adoption"
        ],
        "negative": [
            "rate hike",
            "inflation surge",
            "recession",
            "bankruptcy",
            "war",
            "sanctions",
            "hack",
            "investigation"
        ]
    }

    def analyze(self, headline, market, source=None):

        if market not in ["Forex", "Crypto", "Stocks"]:
            raise ValueError("Unsupported market")

        if not isinstance(headline, str) or not headline.strip():
            raise ValueError("Headline cannot be empty")

        text = headline.lower()

        positive_hits = [
            word for word in self.KEYWORDS["positive"]
            if word in text
        ]

        negative_hits = [
            word for word in self.KEYWORDS["negative"]
            if word in text
        ]

        if len(positive_hits) > len(negative_hits):
            sentiment = "POSITIVE"

        elif len(negative_hits) > len(positive_hits):
            sentiment = "NEGATIVE"

        else:
            sentiment = "NEUTRAL"

        result = {
            "market": market,
            "headline": headline,
            "source": source,
            "sentiment": sentiment,
            "positive_keywords": positive_hits,
            "negative_keywords": negative_hits,
            "verified": False,
            "execution_allowed": False
        }

        record_decision(
            "News Analyst",
            sentiment,
            result
        )

        return result
      
