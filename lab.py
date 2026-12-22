"""
STRATEJI LABORATUVARI: yalnizca gecmis veri testi. Calisan botlara ve hesaplara dokunmaz.
Secim verinin ilk %60'inda yapilir, son %40'inda sinanir.
"""
import logging
import math
import os
from dataclasses import replace

import broker
import ema15
import joker
import market_data
import paper
import simulate
import risk_manager
import strategy
from bot import day_of
from config import CONFIG, for_market

SECONDS = 14400
TRAIN = 0.6
WARMUP = 220
CFG = replace(CONFIG, timeframe_seconds=SECONDS, max_total_drawdown=1.0)


# ---------- veri (hacimli) ----------
def fetch(symbol):
    try:
        import yfinance as yf
        data = yf.Ticker(symbol).history(period="730d", interval="1h", auto_adjust=True)
        rows = [(int(i.timestamp()), float(r.Open), float(r.High), float(r.Low), float(r.Close), float(r.Volume))
                for i, r in data.iterrows()]
        return sorted(r for r in rows if all(math.isfinite(x) for x in r) and min(r[1:5]) > 0
                      and r[3] <= min(r[1], r[4]) and r[2] >= max(r[1], r[4]))
    except Exception as error:
        logging.error("%s verisi alinamadi: %s", symbol, error)
        return []


def resample(rows, seconds=SECONDS):
    out = []
    for t, o, h, l, c, v in rows:
        start = t - t % seconds
        if out and out[-1][0] == start:
            p = out[-1]
            out[-1] = (start, p[1], max(p[2], h), min(p[3], l), c, p[5] + v)
        else:
            out.append((start, o, h, l, c, v))
    return out


# ---------- gostergeler ----------
def series(values, period):
    k, result = 2 / (period + 1), values[0]
    out = []
    for value in values:
        result += (value - result) * k
        out.append(result)
    return out


def sma(values):
    return sum(values) / len(values)


def position_in_range(window):
    high, low = max(c[2] for c in window), min(c[3] for c in window)
    return 50.0 if high == low else 100 * (window[-1][4] - low) / (high - low)


def stochastic(candles):
    return position_in_range(candles[-14:])


def williams(candles):
    return position_in_range(candles[-14:]) - 100


def macd(candles):
    closes = [c[4] for c in candles]
    line = [a - b for a, b in zip(series(closes, 12), series(closes, 26))]
    return line[-1] - series(line, 9)[-1]


def cci(candles):
    typical = [(c[2] + c[3] + c[4]) / 3 for c in candles[-20:]]
    mean = sma(typical)
    deviation = sma([abs(x - mean) for x in typical])
    return 0.0 if deviation == 0 else (typical[-1] - mean) / (0.015 * deviation)


def roc(candles):
    return 100 * (candles[-1][4] / candles[-13][4] - 1)


def awesome(candles):
    middle = [(c[2] + c[3]) / 2 for c in candles[-34:]]
    return sma(middle[-5:]) - sma(middle)


def ultimate(candles):
    pressure, ranges = [], []
    for p, c in zip(candles[-29:], candles[-28:]):
        low, high = min(c[3], p[4]), max(c[2], p[4])
        pressure.append(c[4] - low)
        ranges.append(high - low)
    parts = [sum(pressure[-n:]) / sum(ranges[-n:]) if sum(ranges[-n:]) else 0.5 for n in (7, 14, 28)]
    return 100 * (4 * parts[0] + 2 * parts[1] + parts[2]) / 7


def mfi(candles):
    """Hacim yoksa None."""
    window = candles[-15:]
    typical = [(c[2] + c[3] + c[4]) / 3 for c in window]
    up = sum(t * c[5] for p, t, c in zip(typical, typical[1:], window[1:]) if t > p)
    down = sum(t * c[5] for p, t, c in zip(typical, typical[1:], window[1:]) if t < p)
    if up + down == 0:
        return None
    return 100 * up / (up + down)


def chaikin(candles):
    total, line = 0.0, []
    for c in candles:
        spread = c[2] - c[3]
        total += ((2 * c[4] - c[2] - c[3]) / spread if spread else 0.0) * c[5]
        line.append(total)
    if not any(c[5] for c in candles[-20:]):
        return None
    return series(line, 3)[-1] - series(line, 10)[-1]


# ---------- stratejiler ----------
def cross(function, buy, sell):
    """Gosterge 'buy' seviyesini yukari keserse al, 'sell' ustune cikip geri donerse sat."""
    def signal(candles):
        before, now = function(candles[:-1]), function(candles)
        if before is None or now is None:
            return "HOLD"
        if before <= buy < now:
            return "BUY"
        if before >= sell > now:
            return "SELL"
        return "HOLD"
    return signal


def zero(function):
    def signal(candles):
        before, now = function(candles[:-1]), function(candles)
        if before is None or now is None:
            return "HOLD"
        if before <= 0 < now:
            return "BUY"
        if before >= 0 > now:
            return "SELL"
        return "HOLD"
    return signal


def closes_rsi(candles):
    return strategy.rsi([c[4] for c in candles])


def compass(candles):
    """Pusula: 4 saatlik RSI donusu, yalnizca gunluk RSI 50 ustundeyken."""
    result = cross(closes_rsi, 40, 70)(candles)
    if result == "BUY" and strategy.rsi([c[4] for c in resample(candles, 86400)]) <= 50:
        return "HOLD"
    return result


def chain(candles):
    """Zincir: MACD al verirken trend yukari VE RSI asiri sismemis olmali."""
    result = zero(macd)(candles)
    closes = [c[4] for c in candles]
    if result == "BUY" and not (closes[-1] > strategy.ema(closes, 200) and strategy.rsi(closes) < 70):
        return "HOLD"
    return result


def existing(name):
    return lambda candles: strategy.analyze(candles, name)["action"]


STRATEGIES = {
    "ema": existing("ema"), "trend": existing("trend"), "breakout": existing("breakout"),
    "rsi": cross(closes_rsi, 30, 70), "macd": zero(macd), "stochastic": cross(stochastic, 20, 80),
    "williams": cross(williams, -80, -20), "cci": cross(cci, -100, 100), "roc": zero(roc),
    "awesome": zero(awesome), "ultimate": cross(ultimate, 30, 70),
    "mfi": cross(mfi, 20, 80), "chaikin": zero(chaikin),
    "pusula": compass, "zincir": chain, "joker": joker.signal,
}
NEEDS_VOLUME = ("mfi", "chaikin")


# ---------- test ----------
def drawdown(curve):
    peak, worst = curve[0], 0.0
    for value in curve:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak)
    return 100 * worst


def result(state, curve, rows, start, cfg):
    return {"getiri": (curve[-1] / cfg.starting_capital - 1) * 100, "dusus": drawdown(curve),
            "islem": len(state["trades"]),
            "al_tut": (rows[-1][4] / rows[start][1] - 1) * 100 * cfg.max_position_fraction}


def run_signal(rows, signal, cfg, start, end):
    state, curve = broker.new_state(cfg), [cfg.starting_capital]
    for i in range(start, end):
        candle, past = rows[i], rows[max(0, i - strategy.WINDOW):i]  # gelecegi gormez
        action = signal(past)
        p = state["positions"].get("X")
        if p and action == "SELL":
            broker.sell(state, "X", candle[1], "SINYAL", candle[0], cfg)
        elif not p and action == "BUY":
            risk_manager.update_limits(state, broker.equity(state), day_of(candle[0]), cfg)
            broker.buy(state, "X", candle[1], strategy.atr(past), candle[0], cfg)
        p = state["positions"].get("X")
        if p:
            hit = broker.exit_price(p, candle[:5])
            if hit:
                broker.sell(state, "X", hit[0], hit[1], candle[0], cfg)
            else:
                p["last_price"] = candle[4]
        total = broker.equity(state)
        risk_manager.update_limits(state, total, day_of(candle[0]), cfg)
        curve.append(total)
    if "X" in state["positions"]:
        broker.sell(state, "X", rows[end - 1][4], "TEST_SONU", rows[end - 1][0], cfg)
        curve.append(broker.equity(state))
    return result(state, curve, rows[:end], start, cfg)


def run_grid(rows, cfg, start, end, step=0.02, levels=5, size=0.05, stop=0.05):
    """Spot grid: %2 dustukce parca al, parca %2 cikinca sat. %5 dususte hepsini kapat ve dur."""
    cash, lots, trades, curve = cfg.starting_capital, [], [], [cfg.starting_capital]
    anchor, peak = rows[start][1], cfg.starting_capital

    def close(lot, price):
        fill = price * (1 - cfg.slippage)
        trades.append(fill)
        return lot[1] * fill * (1 - cfg.fee_rate)

    for i in range(start, end):
        price = rows[i][4]  # yalnizca kapanis fiyatiyla islem
        for lot in [x for x in lots if price >= x[0] * (1 + step)]:
            lots.remove(lot)
            cash += close(lot, price)
            anchor = price
        if not lots:
            anchor = max(anchor, price)
        reference = min(x[0] for x in lots) if lots else anchor
        spend = cfg.starting_capital * size
        if len(lots) < levels and price <= reference * (1 - step) and cash >= spend:
            fill = price * (1 + cfg.slippage)
            lots.append((price, spend / (fill * (1 + cfg.fee_rate))))
            cash -= spend
        total = cash + sum(x[1] * price for x in lots)
        peak = max(peak, total)
        curve.append(total)
        if total <= peak * (1 - stop):
            break
    for lot in lots:
        cash += close(lot, rows[i][4])
    curve.append(cash)
    return result({"trades": trades}, curve, rows[:end], start, cfg)


def evaluate(data, name, part):
    out = {}
    for symbol, (market, rows) in data.items():
        if name in NEEDS_VOLUME and (market == "forex" or not any(r[5] for r in rows)):
            continue
        cut = int(len(rows) * TRAIN)
        start, end = (WARMUP, cut) if part == "train" else (cut, len(rows))
        cfg = for_market(CFG, market)
        out[symbol] = (run_grid(rows, cfg, start, end) if name == "grid"
                       else run_signal(rows, STRATEGIES[name], cfg, start, end))
    return out


def mean(results, key):
    return sum(r[key] for r in results.values()) / len(results)


def report(data):
    data = {s: (m, r) for s, (m, r) in data.items() if len(r) * TRAIN > WARMUP + 50}
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    names = [*STRATEGIES, "grid"]
    scores = {}
    for name in names:
        trained = evaluate(data, name, "train")
        if trained:
            scores[name] = mean(trained, "getiri")
    best = max(scores, key=scores.get)
    lines = [f"STRATEJI LABORATUVARI (4 saat, {len(data)} sembol)",
             f"{'strateji':11}{'egitim':>8}{'test':>8}{'al-tut':>8}{'dusus':>7}{'islem':>6}{'arti':>6}"]
    tested = {}
    for name in sorted(scores, key=scores.get, reverse=True):
        r = tested[name] = evaluate(data, name, "test")
        winners = sum(x["getiri"] > 0 for x in r.values())
        lines.append(f"{name:11}{scores[name]:+7.2f}%{mean(r, 'getiri'):+7.2f}%{mean(r, 'al_tut'):+7.2f}%"
                     f"{max(x['dusus'] for x in r.values()):6.1f}%{sum(x['islem'] for x in r.values()):6}"
                     f"{winners:4}/{len(r)}")
    r = tested[best]
    passed = (mean(r, "getiri") > 0 and mean(r, "getiri") > mean(r, "al_tut")
              and sum(x["getiri"] > 0 for x in r.values()) * 2 > len(r)
              and max(x["dusus"] for x in r.values()) < CONFIG.max_total_drawdown * 100
              and sum(x["islem"] for x in r.values()) >= 30)
    lines += ["", f"EGITIMDE SECILEN: {best}",
              "SONUC: Testte olumlu. Kanit DEGILDIR; ayri sanal hesapla izlenebilir." if passed
              else "SONUC: BASARISIZ. Bu strateji sinavi gecemedi.",
              "Not: karar yalnizca secilen stratejiye bakar. Test sutunundan sonradan secmek yanilticidir.",
              "mfi/chaikin hacim ister, dovizde denenmez. joker su an ornek koddur."]
    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    data, hourly = {}, {}
    for market, symbol in CONFIG.symbols:
        raw = fetch(symbol)
        if raw:
            hourly[symbol] = [r[:5] for r in raw]
            data[symbol] = (market, resample(raw))
    text = report(data)
    if data:
        text += "\n\n" + simulate.report(hourly)
    try:
        bist = {s: market_data.fetch_daily(m, s) for m, s in paper.CFG.symbols}
        text += "\n\n" + simulate.report_daily(bist)
    except Exception as error:  # bu ek rapor digerlerini asla bozmasin
        text += f"\n\nGUNLUK BIST OLCUMU: hesaplanamadi ({error})"
    try:
        fast = {symbol: ema15.fetch(symbol) for symbol in ema15.SYMBOLS}
        text += "\n\n" + ema15.report(fast)
        slow = {symbol: ema15.fetch(symbol, "730d", "1h") for symbol in ema15.SYMBOLS}
        text += "\n\n" + ema15.report_hourly(slow)
    except Exception as error:  # bu ek rapor digerlerini asla bozmasin
        text += f"\n\nEMA200 + RSI KESISIMI: hesaplanamadi ({error})"
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write("```\n" + text + "\n```\n")
    if not data:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
