"""Sanal al-sat dongusunun tek turu."""
import logging
import os
import time
from datetime import datetime, timezone

import broker
from agents import capital_guardian, opportunity_hunter
import guards
import hull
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
    if broker.is_short(p):
        if high > p["seen_high"] and high >= p["stop"]:
            return p["stop"], "STOP"
        if low < p["seen_low"] and low <= p["target"]:
            return p["target"], "KAR_AL"
        return None
    if low < p["seen_low"] and low <= p["stop"]:
        return p["stop"], "STOP"
    if high > p["seen_high"] and high >= p["target"]:
        return p["target"], "KAR_AL"
    return None


def index_allows(data, cfg):
    """Endeksin son kapanisi EMA'nin ustundeyse o mumun zamanini, degilse None doner.
    Endeks verisi yoksa alim yapilmaz."""
    closed = data[cfg.index_symbol][1] if cfg.index_symbol in data else []
    if len(closed) < 200:
        log.warning("Endeks filtresi: %s verisi yok veya yetersiz, alim yok", cfg.index_symbol)
        return None
    closes = [c[4] for c in closed[-strategy.WINDOW:]]
    average = strategy.ema(closes, cfg.index_ema)
    open_ = closes[-1] > average
    log.info("Endeks filtresi: %s %.2f, EMA%d %.2f, alim %s", cfg.index_symbol, closes[-1],
             cfg.index_ema, average, "ACIK" if open_ else "KAPALI")
    return closed[-1][0] if open_ else None


def open_hull(state, data, wanted, now, cfg):
    """Saf HullMA+RSI girisleri: ek suzgec yok, yalnizca para yonetimi sinirlari."""
    index_time = None
    if cfg.index_symbol:
        index_time = index_allows(data, cfg)
        if index_time is None:
            return
    ordered = sorted(data, key=lambda s: data[s][2]["score"], reverse=True)
    for symbol in ordered:
        _, closed, signal, raw_candles, raw_closed = data[symbol]
        if signal["action"] not in ("BUY", "SELL") or symbol in state["positions"]:
            continue
        if cfg.long_only and signal["action"] != "BUY":
            continue
        candle_time = closed[-1][0]
        if index_time is not None and index_time < candle_time:
            continue  # endeks verisi hisse sinyalinden eski: teyitsiz alim yok
        closed_at = candle_time + cfg.timeframe_seconds
        if cfg.timeframe_seconds == 86400:
            # gunluk: sinyalden sonraki ILK seansta gir (hafta sonu/tatil araya girebilir)
            after = [c[0] for c in raw_candles if c[0] >= closed_at]
            # ...ve yalnizca seans surerken: eski kapanis fiyatindan alis yazilmaz
            if not after or after[-1] - after[0] >= 43200 or now - after[-1] > 7200:
                continue
        elif now - closed_at >= cfg.timeframe_seconds:  # yalnizca yeni kapanan sinyal mumu
            continue
        # ayni mumdan ikinci giris yok; cikistan once kapanmis mumla geri giris yok
        if state["last_entry"].get(symbol) == candle_time or closed_at <= state["cooldown"].get(symbol, 0):
            continue
        side = "long" if signal["action"] == "BUY" else "short"
        market_cfg = for_market(cfg, wanted[symbol])
        price = raw_candles[-1][4]  # giris: bilinen en son fiyat
        p = broker.open_at_stop(state, symbol, side, price, hull.stop_price(signal),
                                raw_candles[-1][0] + 3600, market_cfg)
        if not p:
            continue
        p["seen_high"] = p["seen_low"] = price
        if raw_closed:
            p["ref"] = [raw_closed[-1][0], raw_closed[-1][4]]
        state["last_entry"][symbol] = candle_time
        log.info("%s %s fiyat %.5f stop %.5f hedef %.5f", "ALIS" if side == "long" else "SHORT",
                 symbol, p["entry"], p["stop"], p["target"])


def run_once(state, fetch, now=None, cfg=CONFIG, veto=None, daily=None):
    """daily: verilirse sinyal mumlari buradan (gunluk strateji); fiyat ve stop takibi saatlik kalir."""
    now = now or time.time()
    data = {}
    wanted = dict((s, m) for m, s in cfg.symbols)
    for symbol in state["positions"]:
        if symbol not in wanted:
            log.warning("%s listede yok, takip edilemiyor", symbol)
    for symbol, market in wanted.items():
        # Ham saatlik mumlar stop/kar-al takibi icin korunur. Strateji
        # yalnizca kapanmis saatlik veriden uretilen tamamlanmis ust mumlari gorur.
        raw_candles = fetch(market, symbol)
        if not raw_candles or now - raw_candles[-1][0] > cfg.max_data_age_candles * cfg.timeframe_seconds:
            log.info("%s: veri yok veya eski (piyasa kapali olabilir)", symbol)
            continue
        raw_closed = market_data.closed_candles(raw_candles, now, 3600)
        if daily:
            candles = market_data.complete_daily(daily(market, symbol), raw_closed, now)
        else:
            candles = market_data.resample(raw_closed, cfg.timeframe_seconds)
        closed = [c for c in candles if c[0] + cfg.timeframe_seconds <= now]
        signal = strategy.analyze(closed, cfg.strategy) if closed else {"action": "HOLD", "score": 0}
        # Ust zaman diliminde henuz tamamlanmis mum bulunmasa bile acik
        # pozisyonlarin koruyucu cikis kontrolleri calismaya devam etmelidir.
        data[symbol] = (candles, closed, signal, raw_candles, raw_closed)

    # 1) Once cikislar
    for symbol in list(state["positions"]):
        if symbol not in data:
            continue
        candles, closed, signal, raw_candles, raw_closed = data[symbol]
        p = state["positions"][symbol]
        if wanted.get(symbol) in ("stock", "bist"):
            adjust_for_corporate_action(p, raw_closed)
        # Acik pozisyon risk takibi daima ham saatlik mumlarla yapilir;
        # boylece 4 saatlik strateji mumu kapanmadan stop tetiklenebilir.
        price, hit = raw_candles[-1][4], None
        for candle in raw_candles:
            if candle[0] == p["opened"]:
                hit = entry_candle_hit(p, candle)
                if hit:
                    break
            # giristen sonraki saatlik mumlar (kapanmis sure dahil)
            if candle[0] > p["opened"] and candle[0] >= p["checked"]:
                hit = broker.exit_price(p, candle)
                p["checked"] = candle[0]
                if hit:
                    break
        way = -1 if broker.is_short(p) else 1
        if not hit and way * (price - p["stop"]) <= 0:
            hit = price, "STOP"
        if not hit and way * (price - p["target"]) >= 0:
            hit = price, "KAR_AL"
        # hull stratejisi yalnizca stop/hedefle cikar
        if (not hit and cfg.strategy != "hull" and closed and signal["action"] == "SELL"
                and closed[-1][0] > p["opened"]):
            hit = price, "TREND_DONDU"
        if hit:
            # borsada bekleyen emir yok: gec fark edilen cikis, simdiki fiyat daha kotuyse ondan
            worse = max if broker.is_short(p) else min
            hit = worse(hit[0], price), hit[1]
        p["last_price"] = price
        if raw_closed:
            p["ref"] = [raw_closed[-1][0], raw_closed[-1][4]]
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
    elif cfg.strategy == "hull":
        open_hull(state, data, wanted, now, cfg)
    else:
        buys = [(d[2]["score"], s) for s, d in data.items()
                if d[2]["action"] == "BUY" and d[0] and d[1]]
        for _, symbol in sorted(buys, reverse=True):
            candles, closed, signal, raw_candles, raw_closed = data[symbol]
            if closed[-1][0] < state["cooldown"].get(symbol, 0):
                continue
            if candles[-1][4] < closed[-1][4] - signal["atr"]:
                continue  # sinyalden sonra fiyat sert dusmus
            reason = guards.discipline(state, now) or guards.critic(
                wanted[symbol], candles[-1][4], signal["atr"], cfg)
            if not reason and veto:
                reason = veto(state, symbol, wanted[symbol], candles[-1][4], signal["atr"], now)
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
            entry_price = candles[-1][4]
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
                # Emir, tamamlanmis sinyal mumunun kapanisinda varsayilir.
                # Mumun icindeki eski saatlik fiyat hareketleri alim sonrasi
                # stop/kar-al kontrolune dahil edilmemelidir.
                p["opened"] = p["checked"] = candles[-1][0] + cfg.timeframe_seconds
                p["seen_high"] = p["seen_low"] = entry_price
                if raw_closed:
                    p["ref"] = [raw_closed[-1][0], raw_closed[-1][4]]
                state["last_entry"][symbol] = p["opened"]
                log.info("ALIS %s fiyat %.5f stop %.5f hedef %.5f", symbol, p["entry"], p["stop"], p["target"])
    return {"bakiye": round(broker.equity(state), 2), "nakit": round(state["cash"], 2),
            "acik": list(state["positions"]), "islem_sayisi": len(state["trades"])}
