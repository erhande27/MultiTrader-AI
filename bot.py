"""Sanal al-sat dongusunun tek turu."""
import logging
import os
import time
from datetime import datetime, timezone

import broker
import market_data
import risk_manager
import strategy
from config import CONFIG, for_market

log = logging.getLogger(__name__)


def day_of(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def run_once(state, fetch, now=None, cfg=CONFIG, veto=None):
    now = now or time.time()
    data = {}
    wanted = dict((s, m) for m, s in cfg.symbols)
    for symbol in state["positions"]:
        if symbol not in wanted:
            log.warning("%s listede yok, takip edilemiyor", symbol)
    for symbol, market in wanted.items():
        candles = market_data.resample(fetch(market, symbol), cfg.timeframe_seconds)
        if not candles or now - candles[-1][0] > cfg.max_data_age_candles * cfg.timeframe_seconds:
            log.info("%s: veri yok veya eski (piyasa kapali olabilir)", symbol)
            continue
        closed = [c for c in candles if c[0] + cfg.timeframe_seconds <= now]
        data[symbol] = (candles, closed, strategy.analyze(closed, cfg.strategy))

    # 1) Once cikislar
    for symbol in list(state["positions"]):
        if symbol not in data:
            continue
        candles, closed, signal = data[symbol]
        p = state["positions"][symbol]
        price, hit = candles[-1][4], None
        for candle in candles:
            # giristen sonraki mumlar (kapali kalinan sure dahil)
            if candle[0] > p["opened"] and candle[0] >= p["checked"]:
                hit = broker.exit_price(p, candle)
                p["checked"] = candle[0]
                if hit:
                    break
        if not hit and price <= p["stop"]:
            hit = price, "STOP"
        if not hit and price >= p["target"]:
            hit = price, "KAR_AL"
        if not hit and signal["action"] == "SELL" and closed[-1][0] > p["opened"]:
            hit = price, "TREND_DONDU"
        p["last_price"] = price
        if hit:
            t = broker.sell(state, symbol, hit[0], hit[1], int(now), for_market(cfg, wanted[symbol]))
            # cikisin oldugu saat mumu kapanmadan geri alim yok
            state["cooldown"][symbol] = candles[-1][0]
            log.info("SATIS %s %s K/Z: %.2f", symbol, t["reason"], t["pnl"])

    total = broker.equity(state)
    risk_manager.update_limits(state, total, day_of(now), cfg)

    # 2) Sonra alimlar, en guclu trend once
    if os.path.exists(cfg.stop_file):
        log.warning("STOP dosyasi var: yeni alim yapilmiyor")
    elif reason := risk_manager.block_reason(state, total, cfg):
        log.warning("Yeni alim yok: %s", reason)
    else:
        buys = [(d[2]["score"], s) for s, d in data.items() if d[2]["action"] == "BUY"]
        for _, symbol in sorted(buys, reverse=True):
            candles, closed, signal = data[symbol]
            if closed[-1][0] < state["cooldown"].get(symbol, 0):
                continue
            if candles[-1][4] < closed[-1][4] - signal["atr"]:
                continue  # sinyalden sonra fiyat sert dusmus
            if veto:
                reason = veto(state, symbol, wanted[symbol], candles[-1][4], signal["atr"], now)
                if reason:
                    log.info("ALIM REDDEDILDI %s: %s", symbol, reason)
                    continue
            p = broker.buy(state, symbol, candles[-1][4], signal["atr"], closed[-1][0],
                           for_market(cfg, wanted[symbol]))
            if p:
                p["opened"] = p["checked"] = candles[-1][0]
                state["last_entry"][symbol] = closed[-1][0]
                log.info("ALIS %s fiyat %.5f stop %.5f hedef %.5f", symbol, p["entry"], p["stop"], p["target"])
    return {"bakiye": round(broker.equity(state), 2), "nakit": round(state["cash"], 2),
            "acik": list(state["positions"]), "islem_sayisi": len(state["trades"])}
