"""Uyarilar: bot cokerse, dusus kilidi devreye girerse, acik pozisyonun verisi gelmezse."""
from datetime import datetime, timezone

import tracker

CRYPTO = ("yahoo", "crypto")
CRYPTO_LIMIT = 12 * 3600
OTHER_LIMIT = 4 * 86400  # hisse/dovizde hafta sonu ve tatil normaldir


def warnings(state, latest, symbols, now):
    """latest: {sembol: son mum zamani veya None}. Ayni uyari tekrar tekrar gonderilmez."""
    out = []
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
