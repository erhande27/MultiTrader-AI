"""
Select settings on the first 60% only, then test once on untouched data.
All assets share one starting balance, cash pool, and portfolio risk limits.
"""
from dataclasses import replace

import market_data
import portfolio_backtester
import strategy
from config import CONFIG

TRAIN = 0.6
TIMEFRAMES = (3600, 14400)


def split_indices(rows, cut_time, seconds):
    """Exclude the candle crossing the split from both train and test."""
    train_end = next((i for i, row in enumerate(rows)
                      if row[0] + seconds > cut_time), len(rows))
    test_start = next((i for i, row in enumerate(rows)
                       if row[0] >= cut_time), len(rows))
    return train_end, test_start


def portfolio_data(data, seconds, part):
    prepared, starts = {}, {}
    for symbol, (market, candles) in data.items():
        if len(candles) < 500:
            continue
        cut_time = candles[int(len(candles) * TRAIN)][0]
        rows = market_data.resample(candles, seconds)
        train_end, test_start = split_indices(rows, cut_time, seconds)
        if part == "train":
            selected, start = rows[:train_end], 0
        else:
            selected, start = rows[:train_end] + rows[test_start:], train_end
        if len(selected) - start < strategy.MIN_CANDLES:
            continue
        prepared[symbol] = (market, selected)
        starts[symbol] = start
    return prepared, starts


def evaluate_portfolio(data, name, seconds, part, cfg=CONFIG):
    prepared, starts = portfolio_data(data, seconds, part)
    if not prepared:
        return None
    run_cfg = replace(cfg, strategy=name, timeframe_seconds=seconds,
                      max_total_drawdown=1.0)
    result = portfolio_backtester.run(prepared, run_cfg, starts)
    result["sembol_sayisi"] = len(prepared)
    return result


def choose(data):
    """Choose only from shared-portfolio training results."""
    scores = {}
    for name in strategy.NAMES:
        for seconds in TIMEFRAMES:
            result = evaluate_portfolio(data, name, seconds, "train")
            scores[name, seconds] = result["getiri"] if result else float("-inf")
    return max(scores, key=scores.get), scores


def report(data):
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    (name, seconds), scores = choose(data)
    lines = ["", "EGITIM bolumu: ortak portfoy getirisi (secim buna gore)"]
    for (n, t), value in sorted(scores.items(), key=lambda x: -x[1]):
        lines.append(f"  {n:9} {t // 3600}s  {value:+6.2f}%")
    result = evaluate_portfolio(data, name, seconds, "test")
    if result is None:
        return "\n".join(lines + ["", "TEST bolumu: yetersiz veri.", "SONUC: DEGERLENDIRILEMEDI."])
    lines += [
        "", f"SECILEN: {name} {seconds // 3600} saat",
        "", "TEST bolumu (secimde kullanilmadi) - TEK ORTAK 1.000 USD PORTFOY",
        f"Varlik sayisi: {result['sembol_sayisi']}",
        f"Bot son bakiye: {result['son_bakiye']:.2f} USD ({result['getiri']:+.2f}%)",
        f"Esit agirlikli al-tut: {result['al_tut_bakiye']:.2f} USD ({result['al_tut_getiri']:+.2f}%)",
        f"Islem: {result['islem']} | Kazanma: {result['kazanma_%']:.1f}% | En buyuk dusus: {result['en_buyuk_dusus_%']:.2f}%",
        f"En fazla ayni anda acik pozisyon: {result['max_acik_pozisyon']}",
        "", "Sembol bazinda kapanmis islemlerin net K/Z katkisi:"
    ]
    for symbol, pnl in sorted(result["sembol_pnl"].items()):
        lines.append(f"  {symbol:10} {pnl:+.2f} USD")
    limit = CONFIG.max_total_drawdown * 100
    if (result["getiri"] > 0 and result["getiri"] > result["al_tut_getiri"]
            and result["en_buyuk_dusus_%"] < limit and result["islem"] > 0):
        lines.append("SONUC: Test bolumunde olumlu. Kanit DEGILDIR; uzun sure sanal izleme gerekir.")
    else:
        lines.append("SONUC: BASARISIZ. Gercek parayla kullanmayin.")
    lines.append(f'config.py icin: strategy = "{name}", timeframe_seconds = {seconds}')
    return "\n".join(lines)
