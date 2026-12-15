"""
Disiplin kurallari: yalnizca YENI ALIMI engelleyebilir.
Satis, stop ve kar-al hicbir zaman engellenmez.
"""
from datetime import datetime, timezone

from config import for_market

MAX_ENTRIES_PER_DAY = 3
LOSS_STREAK = 3
PAUSE_SECONDS = 86400
MAX_COST_TO_RISK = 0.2


def _day(t):
    return datetime.fromtimestamp(t, timezone.utc).date()


def discipline(state, now):
    recent = state["trades"][-LOSS_STREAK:]
    if (len(recent) == LOSS_STREAK and all(t["pnl"] < 0 for t in recent)
            and now - recent[-1]["closed"] < PAUSE_SECONDS):
        return f"ust uste {LOSS_STREAK} zarar, 24 saat mola"
    opened = [t["opened"] for t in state["trades"]] + [p["opened"] for p in state["positions"].values()]
    if sum(_day(t) == _day(now) for t in opened) >= MAX_ENTRIES_PER_DAY:
        return "gunluk alim siniri doldu"
    return None


def critic(market, price, atr, cfg):
    """Ikinci denetci: maliyet/risk oranini kayan nokta toleransiyla denetler."""
    c = for_market(cfg, market)
    risk = c.atr_stop * atr
    cost = 2 * price * (c.fee_rate + c.slippage)
    limit = risk * MAX_COST_TO_RISK
    tolerance = max(1e-12, abs(limit) * 1e-9)
    if risk <= 0 or cost > limit + tolerance:
        return "hareket alani maliyete gore cok dar"
    return None
