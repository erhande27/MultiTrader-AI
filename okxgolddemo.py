"""OKX XAUT DEMO spot round-trip test. Sends at most 0.001 XAUT, demo only."""
import os
import time
from decimal import Decimal, ROUND_DOWN

import okx

INST_ID = "XAUT-USDT"
MAX_SIZE = Decimal("0.001")
FEE_BUFFER = Decimal("1.02")


class DemoTradeError(Exception):
    pass


def floor_to(value, step):
    step = Decimal(str(step))
    if step <= 0:
        raise DemoTradeError("Borsadan gecersiz miktar adimi geldi")
    return (Decimal(str(value)) / step).to_integral_value(rounding=ROUND_DOWN) * step


def wait_filled(client, inst_id, cl_ord_id, sleep=time.sleep, tries=10):
    last = None
    for _ in range(tries):
        last = client.order(inst_id, cl_ord_id)
        if last and last.get("state") == "filled":
            return last
        if last and last.get("state") in ("canceled", "mmp_canceled"):
            break
        sleep(1)
    raise DemoTradeError(
        f"Emir dolumu dogrulanamadi ({cl_ord_id}); son durum: "
        f"{(last or {}).get('state', 'bilinmiyor')}. OKX emirlerini elle kontrol et."
    )


def run_round_trip(client, sleep=time.sleep, now=None):
    """Demo hesaba 0.001 XAUT alir; yalnizca gercekten kullanilabilir bakiyeyi satar."""
    if not getattr(client, "demo", False):
        raise DemoTradeError("ENGELLENDI: Gercek hesapta bu test kesinlikle calismaz")

    info = client.instrument(INST_ID)
    if info.get("state") != "live":
        raise DemoTradeError(f"XAUT enstrumani islemde degil: {info.get('state')}")
    price = Decimal(str(client.ticker(INST_ID)))
    min_size = Decimal(str(info["minSz"]))
    lot_size = Decimal(str(info["lotSz"]))
    size = floor_to(MAX_SIZE, lot_size)
    if price <= 0 or size < min_size:
        raise DemoTradeError("Fiyat veya minimum emir miktari uygun degil")
    required_usdt = price * size * FEE_BUFFER
    available_usdt = Decimal(str(client.available("USDT")))
    baseline_xaut = Decimal(str(client.available("XAUT")))
    if available_usdt < required_usdt:
        raise DemoTradeError(
            f"Yetersiz demo USDT: gerekli yaklasik {required_usdt}, mevcut {available_usdt}"
        )

    stamp = str(int(now if now is not None else time.time() * 1000))
    buy_id = ("xautb" + stamp)[-32:]
    sell_id = ("xauts" + stamp)[-32:]
    lines = [
        f"Mod: DEMO | Urun: {INST_ID}",
        f"Fiyat: {price} USDT",
        f"Alim miktari: {size} XAUT (ust limit {MAX_SIZE} XAUT)",
    ]

    client.market(INST_ID, "buy", size, buy_id)
    bought = wait_filled(client, INST_ID, buy_id, sleep)
    filled_buy = Decimal(str(bought.get("accFillSz") or "0"))
    if filled_buy <= 0:
        raise DemoTradeError("Alim emri doldu gorunuyor ancak gerceklesen miktar sifir")
    lines.append(
        f"ALIM DOLDU: {filled_buy} XAUT | ortalama fiyat: {bought.get('avgPx', 'bilinmiyor')}"
    )

    # Komisyonun hangi para biriminden kesildigine guvenmeden, OKX'in
    # bildirdigi kullanilabilir XAUT bakiyesini esas al.
    current_xaut = Decimal(str(client.available("XAUT")))
    # Never consume XAUT that existed before this test began.
    sellable = floor_to(max(current_xaut - baseline_xaut, Decimal("0")), lot_size)
    if sellable < min_size:
        lines.append(
            f"SATIS GONDERILMEDI: Kullanilabilir XAUT {sellable}; "
            f"minimum satis miktari {min_size}. Demo bakiyesini OKX'te kontrol et."
        )
        return False, lines

    sell_size = min(sellable, filled_buy, MAX_SIZE)
    sell_size = floor_to(sell_size, lot_size)
    if sell_size < min_size:
        lines.append("SATIS GONDERILMEDI: Komisyon sonrasi miktar minimumun altinda.")
        return False, lines

    client.market(INST_ID, "sell", sell_size, sell_id)
    sold = wait_filled(client, INST_ID, sell_id, sleep)
    filled_sell = Decimal(str(sold.get("accFillSz") or "0"))
    if filled_sell <= 0:
        raise DemoTradeError("Satis emrinin gerceklesen miktari sifir")
    lines.append(
        f"SATIS DOLDU: {filled_sell} XAUT | ortalama fiyat: {sold.get('avgPx', 'bilinmiyor')}"
    )
    remaining = Decimal(str(client.available("XAUT")))
    test_remainder = max(remaining - baseline_xaut, Decimal("0"))
    lines.append(f"Son kullanilabilir XAUT: {remaining} (testten kalan: {test_remainder})")
    lines.append("NOT: Komisyon ve fiyat kaymasi nedeniyle USDT bakiyesi azalabilir.")
    return test_remainder < min_size, lines


def main():
    if os.environ.get("ONAY", "").strip() != "EVET":
        raise SystemExit("Emir gonderilmedi. Bilincli onay icin ONAY=EVET gerekli.")
    client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", okx.BASE))
    ok, lines = run_round_trip(client)
    output = "\n".join(["OKX XAUT DEMO AL-SAT TESTI", f"Sonuc: {'BASARILI' if ok else 'KONTROL GEREKLI'}", *lines])
    print(output)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write("```text\n" + output + "\n```\n")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
