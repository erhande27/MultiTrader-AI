"""
GERCEK PARA HAZIRLIGI: KILITLI. Bu dosyada borsaya baglanan veya emir gonderen kod YOKTUR.
Yaptigi tek sey: demo sonuclarini olcup gercege gecis sartlarini raporlamak
ve ileride yazilacak borsa baglantisinin uymasi gereken emir kurallarini tanimlamak.
"""
import os
import time

import broker
import guards  # noqa: F401  (demo ile ayni disiplin kurallari gecerli kalacak)
import paper
import tracker

ACCOUNTS = (("al-sat", paper.CFG.state_file), ("haber ekibi", "newsteam_state.json"))
DEMO_START = "2026-12-05"
MIN_DAYS = 90
MIN_TRADES = 30
MAX_ORDER_USD = 25.0
CONSENT = "GERCEK PARA RISKINI KABUL EDIYORUM"
ADAPTER = None  # borsa secilip test aginda sinanana kadar bos kalir


def readiness(state, days):
    """[(sart, saglandi mi)]"""
    pnl = [t["pnl"] for t in state["trades"]]
    return [(f"en az {MIN_DAYS} gun demo (su an {days})", days >= MIN_DAYS),
            (f"en az {MIN_TRADES} kapanan islem (su an {len(pnl)})", len(pnl) >= MIN_TRADES),
            (f"net kazanc arti (su an {sum(pnl):+.2f} $)", sum(pnl) > 0),
            ("dusus kilidi calismamis", not state["halted"])]


def locks(checks, env, adapter=ADAPTER):
    """Bos liste donmedikce gercek emir YASAK."""
    reasons = [name for name, ok in checks if not ok]
    if env.get("LIVE_TRADING") != CONSENT:
        reasons.append("sahibin yazili onayi yok")
    if adapter is None:
        reasons.append("borsa baglantisi yazilmadi")
    return reasons


def check_order(side, symbol, usd, cash, held_usd, allowed):
    """Ileride her gercek emir buradan gececek: yalnizca spot, kaldirac ve aciga satis yok."""
    if symbol not in allowed:
        return "sembol izinli degil"
    if side not in ("BUY", "SELL") or not usd > 0:
        return "gecersiz emir"
    if side == "BUY" and usd > min(MAX_ORDER_USD, cash):
        return "tutar sinirin veya nakdin ustunde"
    if side == "SELL" and usd > held_usd:
        return "eldekinden fazlasi satilamaz"
    return None


def days_since(start, now):
    return max(0, int((now - time.mktime(time.strptime(start, "%Y-%m-%d"))) // 86400))


def report(now=None, env=os.environ):
    days = days_since(DEMO_START, now or time.time())
    lines = ["GERCEK PARA HAZIRLIK RAPORU", "Mod: DEMO (kilitli)"]
    for label, path in ACCOUNTS:
        if not os.path.exists(path):
            lines += ["", f"{label}: hesap dosyasi yok"]
            continue
        checks = readiness(broker.load(path, paper.CFG), days)
        lines += ["", f"{label}:"] + [f"  {'TAMAM' if ok else 'EKSIK'}  {name}" for name, ok in checks]
        lines.append(f"  Kilit sayisi: {len(locks(checks, env))}")
    lines += ["", "Borsa baglantisi: YAZILMADI. Bu surum gercek emir gonderemez."]
    return "\n".join(lines)


def main():
    text = report()
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("```\n" + text + "\n```\n")
    tracker.send(text)


if __name__ == "__main__":
    main()
