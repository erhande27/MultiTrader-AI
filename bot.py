"""Sanal al-sat dongusunun tek turu."""
import logging
import os
import time
from datetime import datetime, timezone

import broker
from agents import capital_guardian, opportunity_hunter
import guards
import market_data
import risk_manager
import strategy
import sniper_guard
from config import CONFIG, for_market

log = logging.getLogger(__name__)


def day_of(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def adjust_for_corporate_action(p, closed):
    """Hisse bolunmesi/temettude kaynak GECMIS fiyatlari da degistirir.
    Daha once gorulen mumun yeni degeri farkliysa pozisyon ayni oranda duzeltilir."""
    if "ref" not in p:
        return
    when, old = p["ref"]
    new = next((c[4] for c in reversed(closed) if c[0] == when), None)
    if new is None or abs(new / old - 1) < 0.001:
        return
    ratio = new / old
    for key in ("entry", "stop", "target", "last_price", "seen_low", "seen_high"):
        if key in p:
            p[key] *= ratio
    p["qty"] /= ratio
    p["ref"] = [when, new]
    log.warning("Fiyat gecmisi degismis (bolunme/temettu), pozisyon %.4f oraniyla duzeltildi", ratio)


def entry_candle_hit(p, candle):
    """Alim mumunda ALIMDAN SONRA olusan yeni dip/tepe stop veya hedefe degdi mi?"""
    if "seen_low" not in p:
        return None
    _, _, high, low, _ = candle
    if low < p["seen_low"] and low <= p["stop"]:
        return p["stop"], "STOP"
    if high > p["seen_high"] and high >= p["target"]:
        return p["target"], "KAR_AL"
    return None


def run_once(state, fetch, now=None, cfg=CONFIG, veto=None):
    now = now or time.time()
    data = {}
    wanted = dict((s, m) for m, s in cfg.symbols)
    for symbol in state["positions"]:
        if symbol not in wanted:
            log.warning("%s listede yok, takip edilemiyor", symbol)
    for symbol, market in wanted.items():
        raw_candles = fetch(market, symbol)
        candles = market_data.resample(raw_candles, cfg.timeframe_seconds)
        if not raw_candles or not candles or now - raw_candles[-1][0] > cfg.max_data_age_candles * cfg.timeframe_seconds:
            log.info("%s: veri yok veya eski (piyasa kapali olabilir)", symbol)
            continue
        closed = [c for c in candles if c[0] + cfg.timeframe_seconds <= now]
        data[symbol] = (raw_candles, candles, closed, strategy.analyze(closed, cfg.strategy))

    # 1) Once cikislar
    for symbol in list(state["positions"]):
        if symbol not in data:
            continue
        raw_candles, candles, closed, signal = data[symbol]
        p = state["positions"][symbol]
        if wanted.get(symbol) == "stock":
            adjust_for_corporate_action(p, closed)
        # Strateji mumlari yuksek zaman diliminde olabilir; stop takibi daima
        # kaynak saatlik mumlarda yapilir. Boylece 4s mumun kapanmasi beklenmez.
        price, hit = raw_candles[-1][4], None
        for candle in raw_candles:
            if candle[0] == p["opened"]:
                hit = entry_candle_hit(p, candle)
                if hit:
                    break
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
        if hit:
            # borsada bekleyen emir yok: gec fark edilen cikis, simdiki fiyat daha kotuyse ondan
            hit = min(hit[0], price), hit[1]
        p["last_price"] = price
        p["ref"] = [closed[-1][0], closed[-1][4]]
        if hit:
            t = broker.sell(state, symbol, hit[0], hit[1], int(now), for_market(cfg, wanted[symbol]))
            # cikisin oldugu saat mumu kapanmadan geri alim yok
            state["cooldown"][symbol] = raw_candles[-1][0]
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
            raw_candles, candles, closed, signal = data[symbol]
            if closed[-1][0] < state["cooldown"].get(symbol, 0):
                continue
            current_price = raw_candles[-1][4]
            if current_price < closed[-1][4] - signal["atr"]:
                continue  # sinyalden sonra fiyat sert dusmus
            reason = guards.discipline(state, now) or guards.critic(
                wanted[symbol], current_price, signal["atr"], cfg)
            if not reason and veto:
                reason = veto(state, symbol, wanted[symbol], current_price, signal["atr"], now)
            if reason:
                log.info("NOBETCI REDDETTI %s: %s", symbol, reason)
                continue
            guard = sniper_guard.review(closed, wanted[symbol], cfg, signal)
            if not guard["approved"]:
                log.info("SNIPER REDDETTI %s: %s", symbol, guard["reason"])
                continue
            attack = opportunity_hunter.review(closed, signal, for_market(cfg, wanted[symbol]))
            if not attack["approved"]:
                log.info("FORVET REDDETTI %s: %s", symbol, attack["reason"])
                continue
            entry_price = current_price
            stop_price = entry_price - for_market(cfg, wanted[symbol]).atr_stop * signal["atr"]
            defense = capital_guardian.review(
                state, broker.equity(state), entry_price, stop_price,
                for_market(cfg, wanted[symbol]))
            if not defense["approved"]:
                log.info("DEFANS REDDETTI %s: %s", symbol, defense["reason"])
                continue
            log.info("TAKIM ONAYI %s | Forvet %.1f/100 | Defans risk %.2f USD",
                     symbol, attack["score"], defense["risk_amount"])
            p = broker.buy(state, symbol, entry_price, signal["atr"], closed[-1][0],
                           for_market(cfg, wanted[symbol]))
            if p:
                # Emri, son kaynak mumun kapanisindan sonra acilmis sayilir.
                # Boylece giris oncesi saatlik hareketler stop/kar-al tetiklemez.
                p["opened"] = p["checked"] = raw_candles[-1][0] + 3600
                p["seen_high"], p["seen_low"] = raw_candles[-1][2], raw_candles[-1][3]
                p["ref"] = [closed[-1][0], closed[-1][4]]
                state["last_entry"][symbol] = closed[-1][0]
                log.info("ALIS %s fiyat %.5f stop %.5f hedef %.5f", symbol, p["entry"], p["stop"], p["target"])
    return {"bakiye": round(broker.equity(state), 2), "nakit": round(state["cash"], 2),
            "acik": list(state["positions"]), "islem_sayisi": len(state["trades"])}
