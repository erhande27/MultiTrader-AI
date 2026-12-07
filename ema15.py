"""
EMA200 + RSI KESISIMI (15 dakika) - yalnizca GECMIS VERI TESTI. Botlara ve hesaplara dokunmaz.

Kural (kullanicinin tarifi):
  AL = 15 dk mum EMA(200) USTUNDE kapanir VE ayni mumda RSI(14), kendi ortalamasini
       (14 mumluk basit ortalama) asagidan yukari keser.
Varsayimlar (kullanici soylemedi, acikca varsayildi):
  giris  : sinyal mumundan SONRAKI mumun acilisi (+ kayma)
  stop   : sinyal mumunun dibi
  hedef  : riskin 2 kati
  boyut  : bakiyenin %0.5'i risk, tek islem en fazla %25 bakiye
  ayni mumda hem stop hem hedef degerse STOP sayilir (kotumser)
Her sembol kendi 1000 $ hesabiyla, digerlerini beklemeden ayri test edilir.
Yahoo 15 dk veriyi yalnizca son ~60 gun verir: ornek kucuktur, KANIT DEGILDIR.
"""
import logging
import math

from config import CONFIG, for_market

EMA_PERIOD = 200
RSI_PERIOD = 14
SIGNAL_PERIOD = 14
REWARD = 2.0
SYMBOLS = ("BTC-USD", "ETH-USD", "XRP-USD")  # her biri BAGIMSIZ: hangisinde sinyal gelirse orada islem
MIN_STOP = 0.002    # stop mesafesi %0.2'den darsa masraf riski yutar: atla
MAX_STOP = 0.03     # %3'ten genisse boyut cok kuculur: atla
WARMUP = EMA_PERIOD + RSI_PERIOD + SIGNAL_PERIOD


def ema_series(values, period):
    k, result = 2 / (period + 1), sum(values[:period]) / period
    out = [None] * (period - 1) + [result]
    for value in values[period:]:
        result += (value - result) * k
        out.append(result)
    return out


def rsi_series(values, period=RSI_PERIOD):
    out = [None] * len(values)
    if len(values) <= period:
        return out
    changes = [b - a for a, b in zip(values, values[1:])]
    gain = sum(max(c, 0) for c in changes[:period]) / period
    loss = sum(max(-c, 0) for c in changes[:period]) / period

    def value():
        if loss == 0:
            return 100.0 if gain > 0 else 50.0
        return 100 - 100 / (1 + gain / loss)

    out[period] = value()
    for i, c in enumerate(changes[period:], period + 1):
        gain = (gain * (period - 1) + max(c, 0)) / period
        loss = (loss * (period - 1) + max(-c, 0)) / period
        out[i] = value()
    return out


def atr_series(candles, period=14):
    """Wilder ATR; her mum icin o mum kapandiginda bilinen deger."""
    out = [None] * len(candles)
    if len(candles) <= period:
        return out
    ranges = [max(c[2] - c[3], abs(c[2] - p[4]), abs(c[3] - p[4])) for p, c in zip(candles, candles[1:])]
    value = sum(ranges[:period]) / period
    out[period] = value
    for i, r in enumerate(ranges[period:], period + 1):
        value = (value * (period - 1) + r) / period
        out[i] = value
    return out


def signals(candles):
    """Her mum icin True/False: o mum KAPANDIGINDA al sinyali var mi."""
    closes = [c[4] for c in candles]
    ema, rsi = ema_series(closes, EMA_PERIOD), rsi_series(closes)
    average = [None] * len(closes)
    for i in range(len(closes)):
        window = rsi[i - SIGNAL_PERIOD + 1:i + 1] if i >= SIGNAL_PERIOD - 1 else []
        if len(window) == SIGNAL_PERIOD and None not in window:
            average[i] = sum(window) / SIGNAL_PERIOD
    out = [False] * len(closes)
    for i in range(1, len(closes)):
        if None in (ema[i], rsi[i], rsi[i - 1], average[i], average[i - 1]):
            continue
        out[i] = closes[i] > ema[i] and rsi[i - 1] <= average[i - 1] and rsi[i] > average[i]
    return out


def backtest(candles, cfg, start=0, end=None, stop_atr=None):
    """candles: (zaman, acilis, yuksek, dusuk, kapanis, ...). Tek sembol, tek pozisyon.
    stop_atr None: stop sinyal mumunun dibi; sayi: stop = giris - sayi x ATR(14)."""
    end = len(candles) if end is None else end
    flags = signals(candles)
    atrs = atr_series(candles)
    cash, position, curve, trades, skipped = cfg.starting_capital, None, [cfg.starting_capital], [], 0

    def close(price, reason, i):
        nonlocal cash, position
        fill = price * (1 - cfg.slippage)
        proceeds = position["qty"] * fill * (1 - cfg.fee_rate)
        pnl = proceeds - position["cost"]
        trades.append({"pnl": pnl, "r": pnl / position["risk"], "reason": reason, "bars": i - position["bar"]})
        cash += proceeds
        position = None

    for i in range(max(start, WARMUP), end):
        c = candles[i]
        if position:  # giris mumu dahil her mumda once stop, sonra hedef
            if c[3] <= position["stop"]:
                close(min(c[1], position["stop"]), "STOP", i)
            elif c[2] >= position["target"]:
                close(position["target"], "HEDEF", i)
        if not position and i >= 1 and flags[i - 1] and i - 1 >= start:
            signal = candles[i - 1]
            entry = c[1] * (1 + cfg.slippage)
            if stop_atr is None:
                stop = signal[3]
            elif atrs[i - 1] is None:
                continue
            else:
                stop = entry - stop_atr * atrs[i - 1]
            distance = (entry - stop) / entry
            if not (MIN_STOP <= distance <= MAX_STOP):
                skipped += 1
            else:
                equity = cash
                risk = equity * cfg.risk_per_trade
                spend = min(risk / distance, equity * cfg.max_position_fraction)
                qty = spend / (entry * (1 + cfg.fee_rate))
                cost = qty * entry * (1 + cfg.fee_rate)
                if cost <= cash and qty > 0:
                    cash -= cost
                    position = {"qty": qty, "stop": stop, "target": entry + REWARD * (entry - stop),
                                "cost": cost, "risk": qty * (entry - stop), "bar": i}
                    # giris mumunun kendisi de stopu/hedefi vurabilir
                    if c[3] <= stop:
                        close(stop, "STOP", i)
                    elif c[2] >= position["target"]:
                        close(position["target"], "HEDEF", i)
        curve.append(cash + (position["qty"] * c[4] if position else 0.0))
    if position:
        close(candles[end - 1][4], "TEST_SONU", end - 1)
        curve[-1] = cash
    peak, worst = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak)
    first = max(start, WARMUP)
    wins = sum(t["pnl"] > 0 for t in trades)
    return {"getiri": (curve[-1] / cfg.starting_capital - 1) * 100, "dusus": 100 * worst,
            "islem": len(trades), "kazanan": wins, "atlanan": skipped,
            "ort_r": sum(t["r"] for t in trades) / len(trades) if trades else 0.0,
            "al_tut": (candles[end - 1][4] / candles[first][1] - 1) * 100 * cfg.max_position_fraction}


def fetch(symbol, period="60d", interval="15m"):
    try:
        import yfinance as yf
        data = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=True)
        rows = [(int(i.timestamp()), float(r.Open), float(r.High), float(r.Low), float(r.Close))
                for i, r in data.iterrows()]
        return sorted(r for r in rows if all(math.isfinite(x) for x in r) and min(r[1:]) > 0
                      and r[3] <= min(r[1], r[4]) and r[2] >= max(r[1], r[4]))
    except Exception as error:
        logging.error("%s verisi alinamadi: %s", symbol, error)
        return []


VARIANTS = (("A) stop = sinyal mumu dibi", None), ("B) stop = 1.5 x ATR", 1.5))


def report(data, label="15 dk, son ~60 gun", variants=None):
    """data: {sembol: mumlar}. Yalnizca kripto (24 saat acik)."""
    variants = variants or VARIANTS
    data = {s: r for s, r in data.items() if len(r) > WARMUP + 200}
    if not data:
        return f"EMA200 + RSI KESISIMI ({label}): veri yok, degerlendirme yapilamadi."
    cfg = for_market(CONFIG, "yahoo")
    lines = [f"EMA200 + RSI KESISIMI ({label}, yalnizca gecmis veri testi)"]
    verdicts = []
    for title, stop_atr in variants:
        lines += ["", title,
                  f"{'sembol':10}{'donem':>8}{'getiri':>8}{'al-tut':>8}{'dusus':>7}{'islem':>6}{'kazanan':>8}{'ort R':>7}"]
        total = {"islem": 0, "pnl": 0.0}
        for symbol, rows in data.items():
            mid = WARMUP + (len(rows) - WARMUP) // 2
            for label, start, end in (("tumu", 0, len(rows)), ("1.yari", 0, mid), ("2.yari", mid, len(rows))):
                r = backtest(rows, cfg, start, end, stop_atr)
                lines.append(f"{symbol:10}{label:>8}{r['getiri']:+7.2f}%{r['al_tut']:+7.2f}%{r['dusus']:6.1f}%"
                             f"{r['islem']:6}{r['kazanan']:5}/{r['islem']:<2}{r['ort_r']:+7.2f}")
                if label == "tumu":
                    total["islem"] += r["islem"]
                    total["pnl"] += r["getiri"]
        mean = total["pnl"] / len(data)
        enough = total["islem"] >= 30
        lines.append(f"ORTALAMA GETIRI: {mean:+.2f}%  TOPLAM ISLEM: {total['islem']}")
        verdicts.append(enough and mean > 0)
    lines += ["",
              ("SONUC: Ortalamada pozitif; tekrarlanan denemedir, KANIT DEGILDIR, ayri sanal hesapla izlenebilir."
               if any(verdicts) else "SONUC: Kanit yok (ya ortalama getiri pozitif degil ya da islem sayisi 30'un altinda)."),
              f"Varsayim: giris sonraki mum acilisi, hedef 2R, masraf %0.1+%0.05 kayma/yon. {len(variants)} varyant denendi.",
              ]
    return "\n".join(lines)


HOURLY = (("stop = 1.5 x ATR", 1.5),)  # tek, onceden belirlenmis deneme: ayar kurcalanmaz


def report_hourly(data):
    return report(data, "1 saat, son ~2 yil", HOURLY)
