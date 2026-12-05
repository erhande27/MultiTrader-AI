"""
Disiplin kurallari: yalnizca YENI ALIMI engelleyebilir.
Satis, stop ve kar-al hicbir zaman engellenmez.
"""
from datetime import datetime, timezone

from config import for_market

MAX_ENTRIES_PER_DAY = 3     # asiri islem yok
LOSS_STREAK = 3             # ust uste bu kadar zarar -> mola
PAUSE_SECONDS = 86400       # intikam islemi yok: 24 saat bekle
MAX_COST_TO_RISK = 0.2      # maliyet, riskin %20'sini asarsa deme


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
    """Ikinci denetci: islem maliyetine degiyor mu?"""
    c = for_market(cfg, market)
    risk = c.atr_stop * atr
    cost = 2 * price * (c.fee_rate + c.slippage)
    if risk <= 0 or cost > risk * MAX_COST_TO_RISK:
        return "hareket alani maliyete gore cok dar"
    return None
