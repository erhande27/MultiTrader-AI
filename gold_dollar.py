"""
Gunluk altin breakout (yalniz AL) + "dolar ters yonde" filtresi. Yalnizca test ve sinyal raporu; emir vermez.
Filtre fikri Reels'ten, kural sonuc gorulmeden sabitlendi: son kapanan dolar endeksi EMA50 ALTINDA ise al.
"""
import bisect
import time

import gold_lab
import market_data
import strategy
from config import CONFIG, for_market


def day_number(stamp):
    return int((stamp + 6 * 3600) // 86400)  # NY gece yarisi damgalari ayni takvim gunune duser


def dollar_filter(dollar):
    days = [day_number(c[0]) for c in dollar]
    closes = [c[4] for c in dollar]
    weak = [i >= 50 and closes[i] < strategy.ema(closes[max(0, i - 399):i + 1], 50) for i in range(len(closes))]

    def allow(stamp, side):
        i = bisect.bisect_left(days, day_number(stamp)) - 1  # yalnizca onceki gunler
        return i >= 0 and weak[i] == (side > 0)
    return allow


def main():
    import yfinance as yf
    cfg = for_market(CONFIG, "gold")
    gold = gold_lab.daily_history()
    data = yf.Ticker("DX-Y.NYB").history(period="max", interval="1d", auto_adjust=True)
    dollar = market_data.closed_candles(market_data.clean(
        [(i.timestamp(), r.Open, r.High, r.Low, r.Close) for i, r in data.iterrows()]), time.time(), 86400)
    if len(gold) < 800 or len(dollar) < 800:
        raise SystemExit("VERI YETERSIZ")
    third = len(gold) // 3
    edges = (0, gold[third][0], gold[2 * third][0], 9e12)
    for name, allow in (("filtresiz", None), ("dolar filtreli", dollar_filter(dollar))):
        trades = gold_lab.backtest(gold, cfg, (1,), allow)
        print(f"{name} | {gold_lab.summary(trades, cfg.starting_capital)}")
        for n in range(3):
            own = [t for t in trades if edges[n] <= t["time"] < edges[n + 1]]
            print(f"{name} | donem{n + 1} | {gold_lab.summary(own, cfg.starting_capital)}")
    hold = cfg.starting_capital * cfg.max_position_fraction * (gold[-1][4] / gold[220][4] - 1)
    print(f"KIYAS | ayni %25 pozisyonu al-tut: net {hold:+.2f}")
    closes = [c[4] for c in gold]
    window = gold[-strategy.WINDOW:]
    print(f"SINYAL | kapanis {closes[-1]:.2f} EMA200 {strategy.ema(closes[-400:], 200):.2f} "
          f"48 gun tepe {max(c[2] for c in gold[-49:-1]):.2f} sinyal {gold_lab.signal(window)[0]}")


if __name__ == "__main__":
    main()
