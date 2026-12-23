"""Kurallar DONDURULMUS (hull.py + XU030>EMA50, yalnizca long): genis BIST listesi, uzun gecmis. Salt okunur."""
import math
import statistics
import time
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone

import broker
import hull
import paper
import risk_manager
import strategy
from config import for_market
from ema15 import atr_series, rsi_series

NAMES = """AEFES AGHOL AHGAZ AKBNK AKCNS AKFGY AKSA AKSEN ALARK ALBRK ALFAS ARCLK ASELS ASTOR BERA BIENY BIMAS
BIOEN BRSAN BRYAT BUCIM CANTE CCOLA CEMTS CIMSA CWENE DOAS DOHOL ECILC ECZYT EGEEN EKGYO ENJSA ENKAI EREGL EUPWR
FROTO GARAN GENIL GESAN GLYHO GUBRF GWIND HALKB HEKTS IPEKE ISCTR ISDMR ISGYO ISMEN IZENR KARSN KCAER KCHOL
KLSER KONTR KONYA KORDS KOZAA KOZAL KRDMD MAVI MGROS MIATK ODAS OTKAR OYAKC PENTA PETKM PGSUS QUAGR SAHOL SASA
SELEC SISE SKBNK SMRTG SNGYO SOKM TAVHL TCELL THYAO TKFEN TOASO TSKB TTKOM TTRAK TUKAS TUPRS TURSG ULKER VAKBN
VESBE VESTL YKBNK YYLGD ZOREN""".split()
START = "2010-01-01"


def fetch(symbol):
    import yfinance as yf
    try:
        frame = yf.Ticker(symbol).history(start=START, interval="1d", auto_adjust=True)
    except Exception:
        return []
    rows = [(int(i.timestamp()), float(r.Open), float(r.High), float(r.Low), float(r.Close)) for i, r in frame.iterrows()]
    rows = [r for r in rows if all(math.isfinite(x) and x > 0 for x in r[1:]) and r[3] <= min(r[1], r[4])
            and r[2] >= max(r[1], r[4]) and r[0] + 86400 <= time.time()]
    return rows


def clean_jumps(rows, index=False):
    """BIST gunluk limiti asan sicrama = bozuk veri: son sicramadan sonrasi alinir.
    Endekste 2020 olcek degisikligi (1/100) duzeltilir."""
    rows = list(rows)
    last = 0
    for i in range(1, len(rows)):
        ratio = rows[i][4] / rows[i - 1][4]
        if index and ratio < 0.05:
            rows[:i] = [(r[0], *(x / 100 for x in r[1:])) for r in rows[:i]]
        elif ratio > 1.35 or ratio < 0.65:
            last = i
    return rows[last:]


def signals(rows):
    """{mum no: (stop, skor)} - hull.analyze ile ayni kural, hizli hesap."""
    closes = [r[4] for r in rows]
    rsi, atr = rsi_series(closes), atr_series(rows)
    out = {}
    for i in range(220, len(rows)):
        now, before = rsi[i], rsi[i - 1]
        average_now = sum(rsi[i - 13:i + 1]) / 14
        average_before = sum(rsi[i - 14:i]) / 14
        if not (before <= average_before and now > average_now):
            continue
        line = hull.hma(closes[i - 40:i + 1])
        if closes[i] > line and atr[i] > 0:
            out[i] = (line - 1.5 * atr[i], abs(now - average_now))
    return out


date = lambda t: datetime.fromtimestamp(t + 10800, timezone.utc).date()


def index_flags(rows):
    closes = [r[4] for r in rows]
    return {date(rows[i][0]): closes[i] > strategy.ema(closes[max(0, i - 399):i + 1], 50)
            for i in range(200, len(rows))}


def per_signal(data, found, flags):
    """Portfoy siniri yok; sembol basina tek pozisyon. [(yil, R, net %)]"""
    out, open_count = [], 0
    for symbol, rows in data.items():
        busy = 0
        for i, (stop, _) in sorted(found[symbol].items()):
            if i < busy or i + 1 >= len(rows) or not flags.get(date(rows[i][0])):
                continue
            entry = rows[i + 1][1]
            risk = entry - stop
            if risk <= 0:
                continue
            target = entry + 3 * risk
            busy = len(rows)
            for j in range(i + 1, len(rows)):
                _, o, h, l, _ = rows[j]
                price = min(o, stop) if l <= stop else max(o, target) if h >= target else None
                if price is not None:
                    net = price - entry - 0.0015 * (entry + price)
                    out.append((date(rows[i + 1][0]).year, net / risk, 100 * net / entry, date(rows[i + 1][0])))
                    busy = j
                    break
            else:
                open_count += 1
    return out, open_count


def portfolio(data, found, flags, lock):
    cfg = for_market(paper.CFG, "bist")
    if not lock:
        cfg = replace(cfg, max_total_drawdown=1.0)
    by_day = {s: {date(r[0]): i for i, r in enumerate(rows)} for s, rows in data.items()}
    days = sorted({d for m in by_day.values() for d in m if d in flags})
    state = broker.new_state(cfg)
    curve, exposure, halted = [], [], None
    for day in days:
        for symbol in list(state["positions"]):
            i = by_day[symbol].get(day)
            if i is not None:
                hit = broker.exit_price(state["positions"][symbol], data[symbol][i])
                if hit:
                    broker.sell(state, symbol, hit[0], hit[1], data[symbol][i][0], cfg)
        wanted = []
        for symbol, rows in data.items():
            i = by_day[symbol].get(day)
            if i and (i - 1) in found[symbol] and flags.get(date(rows[i - 1][0])):
                wanted.append((found[symbol][i - 1][1], symbol, i))
        for _, symbol, i in sorted(wanted, reverse=True):
            row = data[symbol][i]
            p = broker.open_at_stop(state, symbol, "long", row[1], found[symbol][i - 1][0], row[0], cfg)
            if p:
                hit = broker.exit_price(p, row)
                if hit:
                    broker.sell(state, symbol, hit[0], hit[1], row[0], cfg)
        for symbol, p in state["positions"].items():
            i = by_day[symbol].get(day)
            if i is not None:
                p["last_price"] = data[symbol][i][4]
        total = broker.equity(state)
        risk_manager.update_limits(state, total, day.isoformat(), cfg)
        curve.append((day, total))
        exposure.append((total - state["cash"]) / total)
        if state["halted"] and halted is None:
            halted = day
    return curve, state["trades"], sum(exposure) / len(exposure), halted


def drawdown(values):
    peak, worst = values[0], 0
    for v in values:
        peak = max(peak, v)
        worst = max(worst, 1 - v / peak)
    return 100 * worst


def yearly(curve):
    last, previous, out = {}, curve[0][1], {}
    for day, v in curve:
        last[day.year] = v
    for year, v in sorted(last.items()):
        out[year], previous = 100 * (v / previous - 1), v
    return out


def main():
    index = clean_jumps(fetch("XU030.IS"), index=True)
    data = {}
    for name in NAMES:
        rows = clean_jumps(fetch(name + ".IS"))
        if len(rows) > 500:
            data[name] = rows
    flags = index_flags(index)
    print(f"SONUC veri: {len(data)}/{len(NAMES)} hisse, endeks {date(index[0][0])}..{date(index[-1][0])} ({len(index)} gun)")
    found = {s: signals(r) for s, r in data.items()}

    # hizli hesabin canli kodla (hull.analyze) uyumu
    agree = total = 0
    for symbol in list(data)[:10]:
        rows = data[symbol]
        for i in range(max(220, len(rows) - 300), len(rows)):
            total += 1
            agree += (hull.analyze(rows[max(0, i - 399):i + 1])["action"] == "BUY") == (i in found[symbol])
    print(f"SONUC canli kodla uyum: %{100 * agree / total:.2f} ({total} mum)")

    for label, f in (("filtreli", flags), ("filtresiz", {d: True for d in flags})):
        trades, still_open = per_signal(data, found, f)
        r = [t[1] for t in trades]
        months = defaultdict(list)
        for t in trades:
            months[(t[3].year, t[3].month)].append(t[1])
        mean = statistics.mean(r)
        # ayni aydaki islemler bagimsiz degil: standart hata aylik kumelerden
        error = math.sqrt(sum(sum(x - mean for x in m) ** 2 for m in months.values())) / len(r)
        print(f"SONUC sinyal {label}: n={len(r)} acik={still_open} kazanan=%{100 * sum(x > 0 for x in r) / len(r):.1f} "
              f"ortR={mean:+.3f} %95 aralik=[{mean - 2 * error:+.3f},{mean + 2 * error:+.3f}] ortnet=%{statistics.mean(t[2] for t in trades):+.2f}")
        if label == "filtreli":
            for year in sorted({t[0] for t in trades}):
                v = [t[1] for t in trades if t[0] == year]
                print(f"SONUC yil-sinyal {year}: n={len(v)} ortR={statistics.mean(v):+.2f}")

    days = None
    for label, lock in (("kilitsiz", False), ("kilitli", True)):
        curve, trades, exposure, halted = portfolio(data, found, flags, lock)
        values = [v for _, v in curve]
        years = (curve[-1][0] - curve[0][0]).days / 365.25
        print(f"SONUC bot {label}: {curve[0][0]}..{curve[-1][0]} toplam=%{100 * (values[-1] / 1000 - 1):+.1f} "
              f"yillik=%{100 * ((values[-1] / 1000) ** (1 / years) - 1):+.2f} dusus=%{drawdown(values):.1f} "
              f"islem={len(trades)} ort_yatirimda=%{100 * exposure:.1f} kilit={halted}")
        if not lock:
            days, bot_years = [d for d, _ in curve], yearly(curve)

    # kiyaslar
    closes = {date(r[0]): r[4] for r in index}
    hold = [(d, closes[d]) for d in days if d in closes]
    by_day = {s: {date(r[0]): r[4] for r in rows} for s, rows in data.items()}
    equal, value = [(days[0], 1.0)], 1.0
    for a, b in zip(days, days[1:]):
        changes = [m[b] / m[a] - 1 for m in by_day.values() if a in m and b in m]
        value *= 1 + (sum(changes) / len(changes) if changes else 0)
        equal.append((b, value))
    usd = {date(r[0]): r[4] for r in fetch("USDTRY=X")}
    dollar = [(d, usd[d]) for d in days if d in usd]
    table = {"XU030": hold, "esit agirlik": equal, "dolar": dollar}
    for name, curve in table.items():
        values = [v for _, v in curve]
        years = (curve[-1][0] - curve[0][0]).days / 365.25
        print(f"SONUC kiyas {name}: toplam=%{100 * (values[-1] / values[0] - 1):+.0f} "
              f"yillik=%{100 * ((values[-1] / values[0]) ** (1 / years) - 1):+.1f} dusus=%{drawdown(values):.1f}")
    per_year = {name: yearly(curve) for name, curve in table.items()}
    for year in sorted(bot_years):
        print(f"SONUC yil {year}: bot={bot_years[year]:+.1f} xu030={per_year['XU030'].get(year, 0):+.1f} "
              f"esit={per_year['esit agirlik'].get(year, 0):+.1f} dolar={per_year['dolar'].get(year, 0):+.1f}")


if __name__ == "__main__":
    main()
