"""Uyarilar: bot cokerse, dusus kilidi devreye girerse, acik pozisyonun verisi gelmezse."""
from datetime import datetime, timezone

import tracker
from config import CONFIG

CRYPTO = ("yahoo", "crypto")
CRYPTO_LIMIT = 12 * 3600
OTHER_LIMIT = 4 * 86400  # hisse/dovizde hafta sonu ve tatil normaldir


def warnings(state, latest, symbols, now):
    """latest: {sembol: son mum zamani veya None}. Ayni uyari tekrar tekrar gonderilmez."""
    out = []
    equity = state.get("last_equity")
    day_start = state.get("day_start")
    peak = state.get("peak")
    sent_risk = state.setdefault("risk_alerts", {})
    if equity is not None and day_start and day_start > 0:
        daily_loss = max(0.0, 1.0 - equity / day_start)
        day_key = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
        if daily_loss >= 0.8 * CONFIG.max_daily_loss and sent_risk.get("daily") != day_key:
            sent_risk["daily"] = day_key
            out.append(f"ON UYARI: gunluk kayip %{daily_loss * 100:.2f}; %2 sinirina yaklasiliyor.")
    if equity is not None and peak and peak > 0:
        drawdown = max(0.0, 1.0 - equity / peak)
        if drawdown >= 0.8 * CONFIG.max_total_drawdown and not sent_risk.get("total"):
            sent_risk["total"] = True
            out.append(f"ON UYARI: zirveden dusus %{drawdown * 100:.2f}; %5 toplam dusus kilidine yaklasiliyor.")
    if state["halted"] and not state.get("halt_notified"):
        state["halt_notified"] = True
        out.append("UYARI: %5 dusus kilidi devreye girdi, yeni alim yapilmayacak.")
    markets = {s: m for m, s in symbols}
    sent = state.setdefault("data_alerts", {})
    today = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    for symbol in state["positions"]:
        last = latest.get(symbol)
        limit = CRYPTO_LIMIT if markets.get(symbol) in CRYPTO else OTHER_LIMIT
        if (last is None or now - last > limit) and sent.get(symbol) != today:
            sent[symbol] = today
            out.append(f"UYARI: {symbol} acik pozisyonda ama guncel veri yok, stop kontrol edilemiyor.")
    return out


def run(name, main):
    """Hata olursa Telegram'a haber verir; calisma yine kirmizi biter."""
    try:
        main()
    except KeyboardInterrupt:
        raise
    except BaseException as error:
        try:
            tracker.send(f"HATA: {name} calisamadi. {type(error).__name__}: {str(error)[:200]}")
        except BaseException:
            print("Hata bildirimi gonderilemedi")
        raise
