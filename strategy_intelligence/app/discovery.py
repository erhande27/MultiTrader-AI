"""Search taxonomy for lawful, public-content discovery.

These are query seeds, not a crawler. Connect only approved APIs, licensed datasets,
or user-provided exports; never bypass login, rate limits, or platform restrictions.
"""
MARKET_QUERIES = {
    "gold": ["XAUUSD trading strategy", "gold futures GC trading setup", "gold price action backtest",
             "gold breakout ATR stop", "ทองคำ trading strategy", "estrategia trading oro"],
    "forex": ["forex price action strategy", "EURUSD London session setup", "forex trend following backtest",
              "forex risk reward strategy", "estrategia forex", "forex trading stratégie"],
    "crypto": ["bitcoin trading strategy backtest", "crypto funding rate strategy", "BTC open interest trading",
               "crypto breakout strategy", "estrategia trading bitcoin", "stratégie crypto trading"],
    "equities": ["stock swing trading strategy", "equity momentum strategy backtest", "NASDAQ opening range breakout",
                 "BIST hisse teknik strateji", "estrategia acciones trading", "stratégie bourse"],
    "futures": ["futures order flow strategy", "ES NQ footprint delta setup", "volume profile futures backtest",
                "futures opening range breakout", "estrategia futuros", "stratégie contrats futures"],
}
PROFIT_VIDEO_QUERIES = {
    "gold": ["XAUUSD trading profit today", "gold trade PnL result", "gold trading withdrawal proof",
             "altın işlem kazancı", "ganancia trading oro", "黄金 交易 盈利", "تداول الذهب ربح"],
    "forex": ["forex trading profit today", "EURUSD trade PnL", "forex withdrawal profit",
              "forex işlem kazancı", "ganancia forex", "外汇交易 盈利", "تداول العملات ربح"],
    "crypto": ["crypto trading profit today", "BTC trade PnL result", "bitcoin futures profit",
               "kripto işlem kazancı", "ganancia trading bitcoin", "加密货币 交易 盈利", "تداول بيتكوين ربح"],
    "equities": ["stock trading profit today", "day trading PnL result", "NASDAQ trade profit",
                 "hisse işlem kazancı", "ganancias trading acciones", "股票交易 盈利", "تداول الأسهم ربح"],
    "futures": ["futures trading profit today", "ES NQ trade PnL", "gold futures profit result",
                "vadeli işlem kazancı", "ganancia trading futuros", "期货交易 盈利", "تداول العقود الآجلة ربح"],
}
LANGUAGES = ["en", "es", "pt", "tr", "de", "fr", "ar", "hi", "zh", "ja", "ko"]
PLATFORMS = ["tiktok", "youtube", "public_web", "user_supplied"]

def build_query_catalog(markets=None):
    selected = markets or list(MARKET_QUERIES)
    unknown = sorted(set(selected) - set(MARKET_QUERIES))
    if unknown:
        raise ValueError(f"Unsupported market categories: {', '.join(unknown)}")
    return {
        "markets": {
            market: {"queries": MARKET_QUERIES[market], "profit_video_queries": PROFIT_VIDEO_QUERIES[market],\n                     "languages": LANGUAGES,\n                     "target_content": "creator-claimed trading profit or loss results; claims remain unverified",
                     "source_platforms": PLATFORMS}
            for market in selected
        },
        "collection_policy": "authorized_public_sources_only",
        "live_stream_coverage": "not_exhaustive; depends on platform permissions and available feeds",
    }
