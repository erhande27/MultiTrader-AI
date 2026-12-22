"""
GERCEKCI OLCUM: canli al-sat botunun KENDI kodunu gecmiste 2 saatte bir calistirir.
Ortak bakiye, en fazla 3 pozisyon, dusus kilidi ve
gec fark edilen cikislar dahildir. HABER suzgeci dahil DEGILDIR (gecmis haber yok).
Her an yalnizca o ana kadar KAPANMIS saatlik mumlar gorulur.
"""
import bisect
import logging
from dataclasses import replace

import bot
import broker
import guards
import paper
from config import CONFIG

STEP = 2 * 3600
HISTORY = 2000  # her turda botun gordugu saatlik mum sayisi
TEST = 0.6
HOURLY_CFG = replace(paper.CFG, timeframe_seconds=14400, long_only=False, symbols=CONFIG.symbols,
                     index_symbol="")


def run(hourly, start, end, cfg=HOURLY_CFG, step=STEP):
    """hourly: {sembol: 1 saatlik mumlar}."""
    times = {s: [r[0] for r in rows] for s, rows in hourly.items()}
    state = broker.new_state(cfg)
    curve, halted_at = [cfg.starting_capital], None

    def veto(state, symbol, market, price, atr, now):
        return guards.discipline(state, now) or guards.critic(market, price, atr, cfg)

    def run_once(now):
        def fetch(market, symbol):
            if symbol not in hourly:
                return []
            seen = bisect.bisect_right(times[symbol], now - 3600)
            return hourly[symbol][max(0, seen - HISTORY):seen]
        bot.run_once(state, fetch, now, cfg, veto)

    level = logging.root.manager.disable
    logging.disable(logging.WARNING)
    try:
        now = start - start % 3600 + 35 * 60
        while now <= end:
            run_once(now)
            curve.append(broker.equity(state))
            if state["halted"] and halted_at is None:
                halted_at = now
            now += step
    finally:
        logging.disable(level)
    peak, worst = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak)
    pnl = [t["pnl"] for t in state["trades"]]
    return {"getiri": (curve[-1] / cfg.starting_capital - 1) * 100, "dusus": 100 * worst,
            "islem": len(pnl), "kazanan": sum(x > 0 for x in pnl),
            "acik": len(state["positions"]), "kilit": halted_at}


def hold(hourly, start, end):
    """Esit agirlikli al-tut; botun en yuksek yatirim orani (%75) ile."""
    changes = []
    for rows in hourly.values():
        part = [r for r in rows if start <= r[0] <= end]
        if len(part) > 1:
            changes.append(part[-1][4] / part[0][1] - 1)
    return 75 * sum(changes) / len(changes) if changes else 0.0


def report(hourly):
    hourly = {s: r for s, r in hourly.items() if len(r) > HISTORY}
    if not hourly:
        return "GERCEKCI OLCUM: yeterli veri yok."
    first = max(r[HISTORY][0] for r in hourly.values())
    last = min(r[-1][0] for r in hourly.values())
    if last <= first:
        return "GERCEKCI OLCUM: yeterli veri yok."
    lines = ["GERCEKCI OLCUM (canli al-sat kurallari, haber haric)",
             f"{'donem':12}{'getiri':>8}{'al-tut':>8}{'dusus':>7}{'islem':>6}{'kazanan':>8}  kilit"]
    for label, start in (("tum donem", first), ("son %40", int(first + (last - first) * TEST))):
        r = run(hourly, start, last)
        days = f"{(r['kilit'] - start) / 86400:.0f}. gun" if r["kilit"] else "yok"
        lines.append(f"{label:12}{r['getiri']:+7.2f}%{hold(hourly, start, last):+7.2f}%{r['dusus']:6.1f}%"
                     f"{r['islem']:6}{r['kazanan']:8}  {days}")
    lines.append("Kilit devreye girerse bot o gunden sonra yeni alim yapmaz.")
    return "\n".join(lines)


def run_daily(data, start, cfg=paper.CFG):
    """Botun kendi kodu, gunluk mumlarda. Her gun iki tur: acilista (giris) ve gun sonunda (stop/hedef)."""
    days = sorted({r[0] for rows in data.values() for r in rows if r[0] >= start})
    times = {s: [r[0] for r in rows] for s, rows in data.items()}
    state = broker.new_state(cfg)
    curve, halted_at = [cfg.starting_capital], None
    level = logging.root.manager.disable
    logging.disable(logging.WARNING)
    try:
        for day in days:
            for hours in (1, 2):  # 1: yalnizca acilis goruldu, 2: tum gun
                def seen(symbol):
                    rows = data.get(symbol, [])
                    end = bisect.bisect_right(times.get(symbol, []), day)
                    return rows[max(0, end - 420):end]

                def fetch(market, symbol):
                    out = []
                    for t, o, h, l, c in seen(symbol)[-10:]:
                        out.append((t + 36000, o, o, o, o))
                        if t < day or hours == 2:
                            out.append((t + 39600, o, h, l, c))
                    return out

                bot.run_once(state, fetch, day + 36000 + hours * 3600, cfg,
                             daily=lambda market, symbol: seen(symbol))
            curve.append(broker.equity(state))
            if state["halted"] and halted_at is None:
                halted_at = day
    finally:
        logging.disable(level)
    peak, worst = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak)
    pnl = [t["pnl"] for t in state["trades"]]
    return {"getiri": (curve[-1] / cfg.starting_capital - 1) * 100, "dusus": 100 * worst,
            "islem": len(pnl), "kazanan": sum(x > 0 for x in pnl),
            "acik": len(state["positions"]), "kilit": halted_at}


def report_daily(data):
    data = {s: r for s, r in data.items() if len(r) > 300}
    if not data:
        return "GUNLUK OLCUM: yeterli veri yok."
    first = sorted(r[220][0] for r in data.values())[0]
    last = max(r[-1][0] for r in data.values())
    lines = [f"GUNLUK BIST OLCUMU (canli bot kodu, {len(data)} sembol)",
             f"{'donem':12}{'getiri':>8}{'dusus':>7}{'islem':>6}{'kazanan':>8}  kilit"]
    for label, start in (("tum donem", first), ("son %40", int(first + (last - first) * TEST))):
        r = run_daily(data, start)
        days = f"{(r['kilit'] - start) / 86400:.0f}. gun" if r["kilit"] else "yok"
        lines.append(f"{label:12}{r['getiri']:+7.2f}%{r['dusus']:6.1f}%{r['islem']:6}{r['kazanan']:8}  {days}")
    return "\n".join(lines)
