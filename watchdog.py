"""
ACIL DURUM BEKCISI (SANAL). Yalnizca ACIK pozisyon varken fiyata bakar ve sunlarda SATAR:
  ACIL_STOP    fiyat zarar durdurmanin altinda
  ANI_DUSUS    pozisyon acildiktan sonraki son 4 saatin tepesinden %5 dusus
  KILIT_CIKIS  %5 dusus kilidi devredeyse (kapatmak istemezseniz CLOSE_ON_HALT = False)
Yeni alim YAPMAZ. Gercek emir gondermez. Veri 3 saatten eskiyse (piyasa kapali) dokunmaz.
"""
import glob
import logging
import os
import time

import alerts
import broker
import market_data
import newsteam
import paper
import risk_manager
import tracker
from bot import day_of
from config import CONFIG, for_market

DROP = 0.05
DROP_WINDOW = 4 * 3600
MAX_AGE = 3 * 3600
CLOSE_ON_HALT = True


def evaluate(state, fetch, now, cfg=paper.CFG, close_on_halt=CLOSE_ON_HALT):
    markets = {s: m for m, s in cfg.symbols}
    events = []
    for symbol, p in list(state["positions"].items()):
        candles = fetch(symbol)
        if not candles or now - candles[-1][0] > MAX_AGE:
            continue
        price = candles[-1][4]
        p["last_price"] = price
        reason = None
        way = -1 if broker.is_short(p) else 1
        if way * (price - p["stop"]) <= 0:
            reason = "ACIL_STOP"
        elif cfg.strategy != "hull":  # hull yalnizca stop/hedefle cikar
            recent = [c for c in candles if c[0] >= max(p["opened"], now - DROP_WINDOW)]
            peak = max((c[2] for c in recent), default=price)
            if price <= peak * (1 - DROP):
                reason = "ANI_DUSUS"
        if not reason and close_on_halt and state["halted"]:
            reason = "KILIT_CIKIS"
        if reason:
            t = broker.sell(state, symbol, price, reason, int(now), for_market(cfg, markets.get(symbol, "yahoo")))
            state["cooldown"][symbol] = int(now)
            events.append(f"SATIS {symbol} fiyat {t['exit']:.5g} K/Z {t['pnl']:+.2f} $ ({reason})")
    if events:
        risk_manager.update_limits(state, broker.equity(state), day_of(now), cfg)
    return events


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    now = time.time()
    accounts = [("Al-sat", paper.CFG.state_file, paper.CFG), ("Haber ekibi", newsteam.CFG.state_file, newsteam.CFG)]
    accounts += [(f"Ozel {p[5:-5]}", p, CONFIG) for p in sorted(glob.glob("ozel_*.json"))]
    loaded = [(n, p, broker.load(p, c), c) for n, p, c in accounts if os.path.exists(p)]
    active = [x for x in loaded if x[2]["positions"]]
    if not active:
        print("Acik pozisyon yok, bekci bir sey yapmadi.")
        return
    cache = {}

    def fetch(symbol):
        if symbol not in cache:
            market = next((m for m, s in paper.CFG.symbols if s == symbol), "yahoo")
            cache[symbol] = market_data.fetch(market, symbol, 500)
        return cache[symbol]

    lines = []
    for name, path, state, cfg in active:
        events = evaluate(state, fetch, now, cfg)
        if events:
            broker.save(state, path)
            latest = {s: (cache[s][-1][0] if cache.get(s) else None) for s in state["positions"]}
            lines += [f"{name}: {e}" for e in events] + alerts.warnings(state, latest, cfg.symbols, now)
            broker.save(state, path)
    print("\n".join(lines) or "Acil durum yok.")
    if lines:
        tracker.send("ACIL DURUM BEKCISI (SANAL)\n" + "\n".join(lines))


if __name__ == "__main__":
    alerts.run("Acil durum bekcisi", main)
