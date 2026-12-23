import re
from hashlib import sha256

# Transparent phrase dictionaries. This is multilingual keyword extraction, not
# machine translation or semantic understanding; every match is returned as evidence.
INDICATOR_ALIASES = {
    "RSI": ["rsi", "relative strength index", "endeks göreceli güç", "مؤشر القوة النسبية", "सापेक्ष शक्ति सूचकांक", "相对强弱指数", "相対力指数", "상대강도지수"],
    "MACD": ["macd"],
    "EMA": ["ema", "exponential moving average", "üssel hareketli ortalama", "指数移动平均线", "指数移動平均", "지수이동평균"],
    "SMA": ["sma", "simple moving average", "basit hareketli ortalama", "简单移动平均线", "単純移動平均", "단순이동평균"],
    "VWAP": ["vwap"],
    "ATR": ["atr", "average true range", "ortalama gerçek aralık"],
    "Bollinger Bands": ["bollinger bands", "bollinger bantları", "bandas de bollinger", "bandes de bollinger"],
    "Ichimoku": ["ichimoku"],
    "Fibonacci": ["fibonacci"],
    "Volume Profile": ["volume profile", "hacim profili", "perfil de volumen", "profil de volume"],
    "Order Block": ["order block", "order blocks", "emir bloğu", "bloque de orden"],
    "Liquidity Sweep": ["liquidity sweep", "likidite avı", "liquidity grab", "barrido de liquidez"],
    "Stochastic": ["stochastic", "stokastik"],
    "ADX": ["adx"],
    "HullMA": ["hullma", "hull moving average"],
    "Supertrend": ["supertrend", "super trend"],
}
TIMEFRAME_ALIASES = {
    "1m": ["1m", "1 min", "1 minute", "1 dakika", "1 minuto", "1 minute", "دقيقة واحدة", "1分", "1분"],
    "3m": ["3m", "3 dakika", "3 minutes", "3 minutos"],
    "5m": ["5m", "5 min", "5 dakika", "5 minutos", "5 minutes", "5 dakika", "5 دقائق", "5分", "5분"],
    "15m": ["15m", "15 min", "15 dakika", "15 minutos", "15 minutes"],
    "30m": ["30m", "30 min", "30 dakika", "30 minutos", "30 minutes"],
    "1h": ["1h", "1 hour", "1 saat", "1 hora", "1 heure", "1 stunde"],
    "2h": ["2h", "2 hours", "2 saat", "2 horas", "2 heures"],
    "4h": ["4h", "4 hours", "4 saat", "4 horas", "4 heures", "4 stunden", "4 saat", "4 ساعات", "4小时", "4時間", "4시간"],
    "1d": ["1d", "1 day", "daily", "1 gün", "günlük", "diario", "quotidien"],
    "1w": ["1w", "1 week", "weekly", "1 hafta", "haftalık", "semanal", "hebdomadaire"],
}
MARKET_TERMS = {
    "gold": ["XAUUSD", "GOLD", "GC", "ALTIN", "ORO", "ذهب", "सोना", "黄金", "金"],
    "forex": ["EURUSD", "GBPUSD", "USDJPY", "FOREX", "FX", "DEVİZ", "DIVISAS", "DEVISE", "عملات", "मुद्रा", "外汇", "外国為替", "외환"],
    "crypto": ["BTC", "BITCOIN", "ETH", "ETHEREUM", "CRYPTO", "KRİPTO", "CRIPTOMONEDAS", "بيتكوين", "عملة مشفرة", "क्रिप्टो", "加密货币", "暗号資産", "암호화폐"],
    "equities": ["STOCK", "SHARES", "NASDAQ", "NYSE", "BIST", "HISSE", "ACCIONES", "ACTIONS", "أسهم", "शेयर", "股票", "株式", "주식"],
    "futures": ["FUTURES", "ES", "NQ", "CL", "CONTRACT", "VADELİ", "FUTUROS", "CONTRATS À TERME", "عقود آجلة", "वायदा", "期货", "先物", "선물"],
}
DIRECTION_ALIASES = {
    "long": ["buy", "long", "alış", "al", "comprar", "compra", "acheter", "kaufen", "شراء", "買い", "매수"],
    "short": ["sell", "short", "satış", "sat", "vender", "venta", "vendre", "verkaufen", "بيع", "売り", "매도"],
}
ENTRY_ALIASES = {
    "breakout": ["breakout", "kırılım", "kırılımı", "kırılma", "direnç kırılımı", "ruptura", "rompimento", "cassure", "ausbruch", "اختراق", "ब्रेकआउट", "突破", "ブレイクアウト", "돌파"],
    "breakdown": ["breakdown", "aşağı kırılım", "quiebre bajista"],
    "pullback": ["pullback", "geri çekilme", "düzeltme", "retroceso", "recuo", "repli"],
    "support": ["support", "destek", "soporte", "suporte", "support"],
    "resistance": ["resistance", "direnç", "resistencia", "resistência", "résistance"],
    "order_block": ["order block", "emir bloğu", "bloque de orden"],
    "liquidity_sweep": ["liquidity sweep", "likidite avı", "barrido de liquidez"],
}
STRATEGY_FAMILY_ALIASES = {
    "breakout": ["breakout", "kırılım", "kırılımı", "ruptura", "cassure", "ausbruch", "اختراق", "ब्रेकआउट", "突破", "ブレイクアウト", "돌파"],
    "trend_following": ["trend following", "trend takip", "trend following strategy", "seguir tendencia", "suivre la tendance", "trendfolge", "اتباع الاتجاه", "रुझान का अनुसरण", "趋势跟踪", "トレンドフォロー", "추세추종"],
    "mean_reversion": ["mean reversion", "ortalamaya dönüş", "ortalamaya donus", "reversión a la media", "retour à la moyenne", "العودة إلى المتوسط", "औसत प्रत्यावर्तन", "均值回归", "平均回帰", "평균회귀"],
    "momentum": ["momentum strategy", "momentum stratejisi", "estrategia de momentum", "stratégie momentum", "زخم", "मोमेंटम रणनीति", "动量策略", "モメンタム戦略", "모멘텀 전략"],
    "scalping": ["scalping", "scalp strategy", "scalp işlemi", "مضاربة سريعة", "स्कैल्पिंग", "超短线", "スキャルピング", "스캘핑"],
    "order_flow": ["order flow", "orderflow", "footprint", "delta analysis", "emir akışı", "تدفق الأوامر", "ऑर्डर फ्लो", "订单流", "オーダーフロー", "주문흐름"],
}
EXIT_ALIASES = {
    "stop_loss": ["stop loss", "stop-loss", "zarar durdur", "stop seviy", "stop de pérdida", "stop loss"],
    "take_profit": ["take profit", "kâr al", "kar al", "objetivo de beneficio", "prendre profit"],
    "trailing_stop": ["trailing stop", "iz süren stop", "takip eden stop"],
    "risk_reward": ["risk reward", "risk/reward", "risk ödül", "risk kazanç", "riesgo beneficio"],
    "atr_stop": ["atr stop", "atr ile stop", "atr tabanlı stop"],
}

def _contains(text: str, phrase: str) -> bool:
    # Phrase boundaries avoid ticker/indicator fragments inside unrelated words.
    return bool(re.search(r"(?<![A-Za-z0-9_])" + re.escape(phrase) + r"(?![A-Za-z0-9_])", text, flags=re.IGNORECASE))

def _matches(text: str, aliases: dict) -> list[str]:
    return sorted(key for key, phrases in aliases.items()
                  if any(_contains(text, phrase) for phrase in phrases))

def extract(text: str, declared_market: str = "unknown") -> dict:
    indicators = sorted(key for key, phrases in INDICATOR_ALIASES.items()
                        if any(_contains(text, phrase) for phrase in phrases))
    timeframes = [key for key, phrases in TIMEFRAME_ALIASES.items()
                  if any(_contains(text, phrase) for phrase in phrases)]
    instruments = sorted({term for terms in MARKET_TERMS.values() for term in terms
                          if _contains(text, term)})
    market = declared_market
    if market == "unknown":
        hits = [name for name, terms in MARKET_TERMS.items()
                if any(_contains(text, term) for term in terms)]
        market = hits[0] if len(hits) == 1 else "unknown"

    directions = _matches(text, DIRECTION_ALIASES)
    direction = "both" if len(directions) > 1 else (directions[0] if directions else None)
    entry = _matches(text, ENTRY_ALIASES)
    exits = _matches(text, EXIT_ALIASES)
    families = _matches(text, STRATEGY_FAMILY_ALIASES)
    supported_families = {"breakout", "trend_following", "mean_reversion", "momentum", "scalping", "order_flow"}
    matched_supported = set(families) & supported_families
    backtest_support = (
        "prototype_available" if matched_supported and set(families) <= supported_families
        else "partial_prototype_support" if matched_supported
        else "not_yet_supported"
    )
    evidence_count = len(indicators) + len(timeframes) + len(entry) + len(exits) + bool(direction)
    confidence = round(min(0.95, 0.2 + 0.08 * evidence_count), 2)
    return {
        "name": f"{market.upper()} strategy: " + (", ".join(entry[:2]) or "unspecified setup"),
        "market": market,
        "instruments": instruments,
        "timeframe": timeframes[0] if timeframes else None,
        "direction": direction,
        "indicators": indicators,
        "entry_clues": entry,
        "exit_clues": exits,
        "strategy_families": families,
        "backtest_support": backtest_support,
        "confidence": confidence,
        "evidence_count": evidence_count,
        "extraction_method": "multilingual_keyword_rules",
        "semantic_verification_required": True,
    }

def text_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()
