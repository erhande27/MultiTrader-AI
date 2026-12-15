"""
Durust karsilastirma: ayar, verinin ilk %60'inda secilir,
hic kullanilmayan son %40'ta sinanir.
"""
from dataclasses import replace

import backtester
import market_data
import strategy
from config import CONFIG, for_market

TRAIN = 0.6
TIMEFRAMES = (3600, 14400)


def split_indices(rows, cut_time, seconds):
    """Sinir mumunu iki bolumden de cikar; egitim/test verisi karismasin."""
    train_end = next((i for i, row in enumerate(rows)
                      if row[0] + seconds > cut_time), len(rows))
    test_start = next((i for i, row in enumerate(rows)
                       if row[0] >= cut_time), len(rows))
    return train_end, test_start


def evaluate(market, symbol, candles, name, seconds, part, cfg=CONFIG):
    cut_time = candles[int(len(candles) * TRAIN)][0]
    rows = market_data.resample(candles, seconds)
    train_end, test_start = split_indices(rows, cut_time, seconds)
    # Olcum icin kalici kilit kapali; dusus ayrica raporlanir.
    c = replace(for_market(cfg, market), strategy=name, timeframe_seconds=seconds, max_total_drawdown=1.0)
    if part == "train":
        rows, start = rows[:train_end], 0
    else:
        # Kesim zamanini iceren mum iki bolumden de cikarilir.
        # Test sinyali egitim verisini kullanabilir, ancak testten onceki
        # kismi mumun OHLC degerlerini kesinlikle gormez.
        rows, start = rows[:train_end] + rows[test_start:], train_end
    r = backtester.run(symbol, rows, c, start, market)
    first = rows[min(max(start, strategy.MIN_CANDLES), len(rows) - 1)][1]
    r["getiri"] = (r["son_bakiye"] / c.starting_capital - 1) * 100
    # al-tut: botun tek islem tavani (%25) ile ayni buyuklukte
    r["al_tut"] = (rows[-1][4] / first - 1) * 100 * c.max_position_fraction
    return r


def choose(data):
    """Yalnizca egitim bolumune bakar."""
    scores = {}
    for name in strategy.NAMES:
        for seconds in TIMEFRAMES:
            results = [evaluate(m, s, d, name, seconds, "train") for s, (m, d) in data.items()]
            scores[name, seconds] = sum(r["getiri"] for r in results) / len(results)
    return max(scores, key=scores.get), scores


def report(data):
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    (name, seconds), scores = choose(data)
    lines = ["", "EGITIM bolumu ortalama getiri (secim buna gore)"]
    for (n, t), value in sorted(scores.items(), key=lambda x: -x[1]):
        lines.append(f"  {n:9} {t // 3600}s  {value:+6.2f}%")
    lines += ["", f"SECILEN: {name} {seconds // 3600} saat", "",
              "TEST bolumu (secimde kullanilmadi)",
              f"{'sembol':10}{'getiri':>8}{'al-tut':>8}{'dusus':>7}{'islem':>6}"]
    results = []
    for symbol, (market, candles) in data.items():
        r = evaluate(market, symbol, candles, name, seconds, "test")
        results.append(r)
        lines.append(f"{symbol:10}{r['getiri']:+7.1f}%{r['al_tut']:+7.1f}%{r['en_buyuk_dusus_%']:6.1f}%{r['islem']:6}")
    mean = sum(r["getiri"] for r in results) / len(results)
    hold = sum(r["al_tut"] for r in results) / len(results)
    winners = sum(r["getiri"] > 0 for r in results)
    worst = max(r["en_buyuk_dusus_%"] for r in results)
    lines += ["", f"Ortalama: bot {mean:+.2f}%  al-tut {hold:+.2f}%",
              f"Artida: {winners}/{len(results)}   En kotu dusus: {worst:.1f}%"]
    limit = CONFIG.max_total_drawdown * 100
    if mean > 0 and mean > hold and winners * 2 > len(results) and worst < limit:
        lines.append("SONUC: Test bolumunde olumlu. Kanit DEGILDIR; haftalarca sanal izleyin.")
    else:
        lines.append("SONUC: BASARISIZ. Gercek parayla kullanmayin.")
    lines.append(f'config.py icin: strategy = "{name}", timeframe_seconds = {seconds}')
    return "\n".join(lines)
