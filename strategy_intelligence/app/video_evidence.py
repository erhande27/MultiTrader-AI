"""Heuristic triage for public trading-result videos.

This labels creator claims; it never verifies that a displayed profit is real.
Only compact extracted evidence is persisted. Source transcripts are discarded after
classification and strategy extraction.
"""
import re

TRADE_TERMS = (
    "trading", "trader", "trade", "forex", "fx", "xauusd", "gold", "altın",
    "crypto", "bitcoin", "btc", "ethereum", "eth", "nasdaq", "nyse", "stock",
    "equities", "futures", "options", "scalping", "day trading", "swing trading",
    "buy", "sell", "long", "short", "حساب تداول", "تداول", "交易", "トレード",
    "거래", "forex", "bolsa", "mercado", "trading",
)
PROFIT_RESULT_TERMS = (
    "made money", "made $", "earned",
    "gained", "winning trade", "winner", "tp hit", "target hit", "closed green",
    "green day", "profit booked", "withdrawal proof", "kâr", "kar ettim",
    "kâr ettim", "kazanç", "kazandım", "artıdayım", "hedef geldi", "tp oldu",
    "günlük kazanç", "ganancia", "beneficio", "lucro", "ربح", "مكسب",
    "盈利", "赚钱", "利益", "儲かった", "수익", "이익",
)
PROFIT_CONTEXT_TERMS = ("profit", "pnl", "p&l", "in profit")
NON_RESULT_PROFIT_CONTEXT = re.compile(
    r"\b(?:profit\s+target|take\s+profit|profit\s+factor|profitability|profit[- ]taking|risk\s*/?\s*reward)\b",
    re.IGNORECASE,
)
LOSS_TERMS = (
    "losing trade", "stop loss hit", "trade at a loss", "closed at a loss", "closed red", "drawdown", "red day", "lost money",
    "zarar ettim", "zararla kapattım", "işlem zararla kapandı", "kayıp yaşadım", "stop oldum", "pérdida", "prejuízo",
    "خسارة", "亏损", "損失", "손실",
)
PROMOTION_TERMS = (
    "guaranteed profit", "risk free", "no risk", "no loss", "100% win rate",
    "vip signals", "paid signals", "signal group", "join my telegram",
    "copy trade", "copytrading", "buy my course", "paid mentorship",
    "dm me", "whatsapp me", "guaranteed returns", "double your account",
    "garantili kazanç", "risksiz kazanç", "sinyal grubu", "vip grup",
    "señales vip", "ganancia garantizada", "ربح مضمون",
)
PERCENT_RE = re.compile(r"(?<![A-Za-z0-9])(?:[+＋-]?\s*\d{1,4}(?:[.,]\d+)?\s*%)")
CURRENCY_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:[$€£₺]\s?\d[\d.,]*|\d[\d.,]*\s?(?:USD|USDT|EUR|GBP|TRY|TL))",
    re.IGNORECASE,
)

def _hits(text: str, terms: tuple[str, ...]) -> list[str]:
    lowered = text.casefold()
    return sorted({term for term in terms if term.casefold() in lowered})

def assess_video_text(text: str, extracted: dict | None = None) -> dict:
    """Classify trading-video text and extract claims as unverified evidence."""
    text = (text or "")[:60000]
    trade_hits = _hits(text, TRADE_TERMS)
    numeric_claims = sorted(set(PERCENT_RE.findall(text) + CURRENCY_RE.findall(text)))[:12]
    profit_hits = _hits(text, PROFIT_RESULT_TERMS)
    generic_profit_hits = _hits(text, PROFIT_CONTEXT_TERMS)
    if generic_profit_hits and numeric_claims and not NON_RESULT_PROFIT_CONTEXT.search(text):
        profit_hits.extend(generic_profit_hits)
    loss_hits = _hits(text, LOSS_TERMS)
    promotion_flags = _hits(text, PROMOTION_TERMS)
    extracted = extracted or {}
    indicators = extracted.get("indicators") or []
    timeframes = extracted.get("timeframes") or ([extracted["timeframe"]] if extracted.get("timeframe") else [])
    entries = extracted.get("entry_clues") or []
    exits = extracted.get("exit_clues") or []
    families = extracted.get("strategy_families") or []
    is_trade_related = bool(trade_hits)
    if not is_trade_related:
        content_type = "not_trade_related"
        claimed_outcome = "unknown"
    elif profit_hits and loss_hits:
        content_type = "mixed_result_claim"
        claimed_outcome = "mixed"
    elif profit_hits:
        content_type = "profit_claim_video"
        claimed_outcome = "profit"
    elif loss_hits:
        content_type = "loss_claim_video"
        claimed_outcome = "loss"
    elif indicators or timeframes or entries or exits or families:
        content_type = "strategy_explanation"
        claimed_outcome = "not_stated"
    else:
        content_type = "trade_related_unclassified"
        claimed_outcome = "not_stated"

    detail_points = (len(indicators) * 2 + len(timeframes) * 2 + len(entries) * 2
                     + len(exits) * 2 + len(families))
    detail_score = round(min(1.0, detail_points / 10), 2)
    context_score = round(min(1.0, len(trade_hits) / 4), 2)
    claim_strength = "none"
    if profit_hits or loss_hits:
        claim_strength = "high" if numeric_claims and len(profit_hits or loss_hits) >= 2 else "medium" if numeric_claims else "low"

    return {
        "content_type": content_type,
        "is_trade_related": is_trade_related,
        "claimed_outcome": claimed_outcome,
        "profit_claim_detected": bool(profit_hits or (generic_profit_hits and not NON_RESULT_PROFIT_CONTEXT.search(text))),
        "profit_claim_terms": profit_hits,
        "loss_claim_terms": loss_hits,
        "numeric_claims_unverified": numeric_claims,
        "claim_strength": claim_strength,
        "promotion_flags": promotion_flags,
        "trade_context_score": context_score,
        "strategy_detail_score": detail_score,
        "strategy_detail_fields": {
            "indicators": indicators,
            "timeframes": timeframes,
            "entry_clues": entries,
            "exit_clues": exits,
            "strategy_families": families,
        },
        "verified_profit": False,
        "requires_independent_verification": True,
    }
