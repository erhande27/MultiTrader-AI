"""
GOLGE ISLEM (OKX DEMO): al-sat botunun SANAL pozisyonlarini OKX demo hesabinda aynalar.
- Kararlari bot verir; burasi yalnizca tekrarlar. Istemci demo=True ile kurulur.
- Emir basina en fazla live.MAX_ORDER_USD (25 $), yalnizca BTC/ETH/SOL.
- Her turda mutabakat: fark, STOP dosyasi veya dusus kilidi varsa YENI ALIM yapilmaz (satis serbest).
- Borsada zarar durdurma her alimdan hemen sonra konur.
"""
import json
import os
import time

import alerts
import executor
import live
import okx
import tracker

STATE = "okx_shadow.json"
PAPER = "paper_state.json"
MAX_PRICE_GAP = 0.015


def load(path=STATE):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    return {"baseline": None, "positions": {}, "log": []}


def save(state, path=STATE):
    with open(path + ".tmp", "w", encoding="utf-8") as file:
        json.dump(state, file, indent=2)
    os.replace(path + ".tmp", path)


def sync(client, paper, shadow, now, sleep=time.sleep, stop_file=executor.STOP_FILE, persist=lambda: None):
    """Donus: (olaylar, sorunlar, notlar)."""
    events, problems, notes = [], [], []
    wanted = {s: p for s, p in paper["positions"].items() 
              if s in executor.ALLOWED and p.get("side", "long") == "long"}  # spot hesapta short yok
    if shadow["baseline"] is None:
        shadow["baseline"] = {s: client.total(s[:-4]) for s in executor.ALLOWED}
        persist()
    held = shadow["positions"]

    # 1) Borsadaki stop kendiliginden tetiklendi mi?
    for symbol, pos in list(held.items()):
        inst = executor.inst_of(symbol)
        left = client.total(inst.split("-")[0]) - shadow["baseline"][symbol]
        if not executor.own_stops(client, inst) and left < pos["qty"] * 0.5:
            events.append(f"BORSA STOPU TETIKLENDI {symbol} (demo)")
            shadow["log"].append({"symbol": symbol, "reason": "BORSA_STOP", "time": int(now)})
            del held[symbol]
            persist()

    # 2) Bot satti ise borsada da sat (satis hicbir zaman engellenmez)
    for symbol, pos in list(held.items()):
        if symbol in wanted:
            continue
        try:
            executor.sell(client, symbol, pos["qty"], f"{symbol}{pos['opened']}", sleep)
            events.append(f"SATIS {symbol} {pos['qty']:g} (demo)")
            shadow["log"].append({"symbol": symbol, "reason": "BOT_SATTI", "time": int(now)})
            del held[symbol]
            persist()
        except Exception as error:
            problems.append(f"{symbol} satilamadi: {str(error)[:150]}")

    # 3) Mutabakat
    problems += executor.reconcile(client, {s: p["qty"] for s, p in held.items()}, shadow["baseline"])

    # 4) Yeni alimlar
    if problems:
        notes.append("Mutabakat sorunu var: yeni alim yapilmadi")
    elif os.path.exists(stop_file):
        notes.append("STOP dosyasi var: yeni alim yapilmadi")
    elif paper.get("halted"):
        notes.append("Bot dusus kilidinde: yeni alim yapilmadi")
    else:
        for symbol, p in wanted.items():
            if symbol in held:
                continue
            inst = executor.inst_of(symbol)
            price = client.ticker(inst)
            if abs(price / p["entry"] - 1) > MAX_PRICE_GAP:
                notes.append(f"{symbol}: OKX fiyati botun giris fiyatindan uzak, atlandi")
                continue
            if price <= p["stop"] * 1.003:
                notes.append(f"{symbol}: fiyat zarar durdurmaya cok yakin, atlandi")
                continue
            usd = min(live.MAX_ORDER_USD, p["qty"] * p["entry"])
            try:
                result = executor.buy(client, symbol, usd, p["stop"], client.total("USDT"),
                                      f"{symbol}{p['opened']}", sleep, stop_file)
            except Exception as error:
                problems.append(f"{symbol} alinamadi: {str(error)[:150]}")
                continue
            held[symbol] = {"qty": result["qty"], "stop_id": result["stop_id"], "opened": p["opened"],
                            "price": result["price"]}
            shadow["log"].append({"symbol": symbol, "reason": "ALIM", "time": int(now)})
            events.append(f"ALIS {symbol} {result['qty']:g} fiyat {result['price']:g} stop {p['stop']:g} (demo)")
            persist()
    return events, problems, notes


def main():
    if not os.path.exists(PAPER):
        raise SystemExit(f"{PAPER} yok")
    with open(PAPER, encoding="utf-8") as file:
        paper = json.load(file)
    client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", okx.BASE))
    shadow = load()
    events, problems, notes = sync(client, paper, shadow, time.time(), persist=lambda: save(shadow))
    save(shadow)
    lines = ["OKX GOLGE ISLEM (DEMO)", *events, *[f"SORUN: {p}" for p in problems], *notes,
             f"Aynalanan pozisyon: {', '.join(shadow['positions']) or 'yok'}",
             f"Botun acik pozisyonu: {', '.join(paper['positions']) or 'yok'}"]
    text = "\n".join(lines)
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("```\n" + text + "\n```\n")
    if (events or problems) or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        tracker.send(text)
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    alerts.run("OKX golge islem", main)
