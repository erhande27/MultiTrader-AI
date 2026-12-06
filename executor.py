"""
Emir yurutucu (OKX spot). Her emir live.check_order() ve STOP dosyasindan gecer.
Alimin hemen ardindan BORSA TARAFINDA zarar durdurma emri verilir; verilemezse pozisyon geri kapatilir.
Bu dosya hicbir workflow'a bagli degildir; yalnizca ileride ayri bir calistirici cagirir.
"""
import os
import re
import time
from decimal import ROUND_DOWN, Decimal

import live

ALLOWED = ("BTC-USD", "ETH-USD", "SOL-USD")  # Yahoo adi; OKX karsiligi -USDT
STOP_FILE = "STOP"


class ExecError(Exception):
    pass


def inst_of(symbol):
    if symbol not in ALLOWED:
        raise ExecError(f"{symbol} izinli degil")
    return symbol[:-4] + "-USDT"


def floor_to(value, step):
    step = Decimal(str(step))
    return (Decimal(str(value)) / step).to_integral_value(ROUND_DOWN) * step


def clean_id(prefix, key):
    return re.sub(r"[^A-Za-z0-9]", "", prefix + str(key))[:32]


def wait_filled(client, inst, cl_id, sleep=time.sleep, tries=6):
    for _ in range(tries):
        row = client.order(inst, cl_id)
        if row and row.get("state") == "filled":
            return row
        if row and row.get("state") in ("canceled", "mmp_canceled"):
            break
        sleep(1)
    raise ExecError(f"Emir dolmadi: {cl_id}")


def buy(client, symbol, usd, stop_price, cash, key, sleep=time.sleep, stop_file=STOP_FILE):
    """Alim + borsa tarafinda stop. Donus: {'qty','price','stop_id'}."""
    if os.path.exists(stop_file):
        raise ExecError("STOP dosyasi var")
    problem = live.check_order("BUY", symbol, usd, cash, 0, ALLOWED)
    if problem:
        raise ExecError(problem)
    inst = inst_of(symbol)
    info = client.instrument(inst)
    price = client.ticker(inst)
    size = floor_to(usd / price, info["lotSz"])
    if size < Decimal(info["minSz"]):
        raise ExecError("tutar borsanin en kucuk emir buyuklugunun altinda")
    cl_id = clean_id("mtb", key)
    client.market(inst, "buy", size, cl_id)
    done = wait_filled(client, inst, cl_id, sleep)
    base = inst.split("-")[0]
    fee = Decimal(done.get("fee") or "0")
    held = Decimal(done["accFillSz"]) + (fee if done.get("feeCcy") == base else Decimal(0))  # komisyon coinden kesilir
    held = floor_to(held, info["lotSz"])
    trigger = floor_to(stop_price, info["tickSz"])
    try:
        stop = client.stop(inst, held, trigger, clean_id("mts", key))
    except Exception as error:
        try:
            client.market(inst, "sell", held, clean_id("mtx", key))
        finally:
            raise ExecError(f"Stop verilemedi, pozisyon geri kapatildi: {error}") from None
    return {"qty": float(held), "price": float(done.get("avgPx") or price), "stop_id": stop["algoId"]}


def own_stops(client, inst):
    """Yalnizca bu sistemin koydugu stoplar (kimligi mts ile baslar)."""
    return [r for r in client.pending_stops(inst) if str(r.get("algoClOrdId", "mts")).startswith("mts")]


def sell(client, symbol, qty, key, sleep=time.sleep):
    """Bot kaydindaki miktari satar; hesapta baska coin varsa dokunmaz.
    Once kendi stoplarini iptal eder. Satis HICBIR ZAMAN engellenmez."""
    inst = inst_of(symbol)
    for row in own_stops(client, inst):
        client.cancel_stop(inst, row["algoId"])
    info = client.instrument(inst)
    for attempt in range(3):  # iptal edilen stopun kilidi cozulsun
        have = client.available(inst.split("-")[0])
        if have >= qty * 0.999:
            break
        sleep(1)
    size = floor_to(min(qty, have), info["lotSz"])
    if size < Decimal(info["minSz"]):
        return None
    cl_id = clean_id("mtq", key)
    client.market(inst, "sell", size, cl_id)
    return wait_filled(client, inst, cl_id, sleep)


def reconcile(client, expected, baseline=None, tolerance=0.02):
    """expected: {sembol: bot kaydindaki miktar}; baseline: {sembol: hesapta onceden olan miktar}
    (demo hesapta hazir bakiye olur). Sorun listesi doner; bos = uyumlu."""
    problems, baseline = [], baseline or {}
    for symbol in ALLOWED:
        inst = inst_of(symbol)
        have = client.total(inst.split("-")[0]) - baseline.get(symbol, 0.0)
        want = expected.get(symbol, 0.0)
        if abs(have - want) > max(tolerance * want, 1e-9) and not (want == 0 and have < 1e-6):
            problems.append(f"{symbol}: borsada {have:g}, kayitta {want:g}")
        stops = own_stops(client, inst)
        if want > 0 and not stops:
            problems.append(f"{symbol}: borsada zarar durdurma emri YOK")
    return problems
