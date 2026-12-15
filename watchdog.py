"""
ACIL DURUM BEKCISI (SANAL). Yalnizca ACIK pozisyon varken fiyata bakar ve sunlarda SATAR:
  ACIL_STOP    fiyat zarar durdurmanin altinda
  ANI_DUSUS    pozisyon acildiktan sonraki son 4 saatin tepesinden %5 dusus
  KILIT_CIKIS  %5 dusus kilidi devredeyse (kapatmak istemezseniz CLOSE_ON_HALT = False)
Yeni alim YAPMAZ. Gercek emir gondermez. Stop icin taze 1 dakikalik fiyat, ani dusus icin en fazla 3 saatlik gecmis veri kullanir.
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
import stop_watcher
import tracker
from bot import day_of
from config import for_market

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
        if price <= p["stop"]:
            reason = "ACIL_STOP"
        else:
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


def evaluate_live(state, quote_fetch, history_fetch, now,
                  cfg=paper.CFG, close_on_halt=CLOSE_ON_HALT):
    """Use fresh one-minute quotes for stops; hourly history is only for 4h drop detection."""
    markets = {symbol: market for market, symbol in cfg.symbols}
    before = len(state["trades"])
    watch = stop_watcher.check_positions(
        state, quote_fetch, markets, now=now, cfg=cfg)
    events = [
        f"SATIS {trade['symbol']} fiyat {trade['exit']:.5g} "
        f"K/Z {trade['pnl']:+.2f} $ ({trade['reason']})"
        for trade in state["trades"][before:]
    ]

    # The live stop check is independent; stale history cannot veto it.
    for symbol in watch["checked"]:
        position = state["positions"].get(symbol)
        if not position:
            continue
        price = float(position["last_price"])
        reason = None
        if close_on_halt and state["halted"]:
            reason = "KILIT_CIKIS"
        else:
            candles = history_fetch(symbol)
            if candles and now - candles[-1][0] <= MAX_AGE:
                recent = [c for c in candles
                          if c[0] >= max(position["opened"], now - DROP_WINDOW)]
                peak = max((c[2] for c in recent), default=price)
                if price <= peak * (1 - DROP):
                    reason = "ANI_DUSUS"
        if reason:
            trade = broker.sell(state, symbol, price, reason, int(now),
                                for_market(cfg, markets[symbol]))
            state["cooldown"][symbol] = int(now)
            events.append(
                f"SATIS {symbol} fiyat {trade['exit']:.5g} "
                f"K/Z {trade['pnl']:+.2f} $ ({reason})"
            )

    if events:
        risk_manager.update_limits(state, broker.equity(state), day_of(now), cfg)
    return events, watch


def notify(lines, manual=False, send=None):
    """Send watchdog events and health warnings to Telegram; manual runs get a status."""
    if not lines and not manual:
        return False
    message = "\n".join(lines) if lines else "Acil durum yok."
    (send or tracker.send)("ACIL DURUM BEKCISI (SANAL)\n" + message[:3900])
    return True


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    now = time.time()
    accounts = [("Al-sat", paper.CFG.state_file, paper.CFG), ("Haber ekibi", newsteam.CFG.state_file, newsteam.CFG)]
    accounts += [(f"Ozel {p[5:-5]}", p, paper.CFG) for p in sorted(glob.glob("ozel_*.json"))]
    loaded = [(n, p, broker.load(p, c), c) for n, p, c in accounts if os.path.exists(p)]
    active = [x for x in loaded if x[2]["positions"]]
    if not active:
        lines = ["Acik pozisyon yok, bekci bir sey yapmadi."]
        print(lines[0])
        notify(lines, manual=os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
        return

    quote_cache = {}
    history_cache = {}

    def fetch_quote(market, symbol):
        if symbol not in quote_cache:
            quote_cache[symbol] = market_data.fetch_quote(market, symbol)
        return quote_cache[symbol]

    def fetch_history(symbol, cfg):
        if symbol not in history_cache:
            market = next((m for m, s in cfg.symbols if s == symbol), None)
            history_cache[symbol] = market_data.fetch(market, symbol, 500) if market else []
        return history_cache[symbol]

    lines = []
    for name, path, state, cfg in active:
        events, watch = evaluate_live(
            state, fetch_quote, lambda symbol: fetch_history(symbol, cfg), now, cfg)
        latest = {
            symbol: quote.get("timestamp") if quote else None
            for symbol, quote in quote_cache.items()
        }
        if not watch["healthy"]:
            lines.append(f"{name}: UYARI - stop izleme sagliksiz; eksik/eski fiyatla pozisyon kapatilamadi.")
        if events or not watch["healthy"]:
            broker.save(state, path)
            lines += [f"{name}: {event}" for event in events]
            lines += alerts.warnings(state, latest, cfg.symbols, now)
            broker.save(state, path)
    report = "\n".join(lines) or "Acil durum yok."
    print(report)
    notify(lines, manual=os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")


if __name__ == "__main__":
    alerts.run("Acil durum bekcisi", main)
