"""
Robust strategy selection using three chronological folds inside the training window.
The final holdout remains untouched until the selected candidate is evaluated once.
All folds use a fresh shared-cash paper portfolio.
"""
from dataclasses import replace
import math

import market_data
import portfolio_backtester
import strategy
from config import CONFIG

TRAIN = 0.6
TIMEFRAMES = (3600, 14400)
WALK_FORWARD_FOLDS = 3
# Small, pre-declared grid. Tuning stays inside training folds; final holdout is untouched.
RISK_REWARD_GRID = ((1.5, 2.0), (2.0, 2.0), (2.5, 2.0),
                    (2.0, 2.5), (2.0, 3.0), (2.5, 3.0))


def split_indices(rows, cut_time, seconds):
    """Exclude the candle crossing the split from both train and test."""
    train_end = next((i for i, row in enumerate(rows)
                      if row[0] + seconds > cut_time), len(rows))
    test_start = next((i for i, row in enumerate(rows)
                       if row[0] >= cut_time), len(rows))
    return train_end, test_start


def _common_cut_time(data):
    """Use one calendar boundary for every asset in the shared portfolio."""
    eligible = [candles for _, candles in data.values() if len(candles) >= 500]
    if not eligible:
        return None
    common_start = max(rows[0][0] for rows in eligible)
    common_end = min(rows[-1][0] for rows in eligible)
    if common_end <= common_start:
        return None
    return int(common_start + (common_end - common_start) * TRAIN)


def portfolio_data(data, seconds, part):
    """Split every symbol at the same timestamp to keep shared-cash periods aligned."""
    cut_time = _common_cut_time(data)
    if cut_time is None:
        return {}, {}
    prepared, starts = {}, {}
    for symbol, (market, candles) in data.items():
        if len(candles) < 500:
            continue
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


def _training_folds(data, seconds, folds=WALK_FORWARD_FOLDS):
    """Build chronological validation windows, retaining prior candles as warm-up."""
    training, _ = portfolio_data(data, seconds, "train")
    training = {s: (m, rows) for s, (m, rows) in training.items() if len(rows) > 220}
    if not training:
        return []

    common_start = max(rows[220][0] for _, rows in training.values() if len(rows) > 220)
    common_end = min(rows[-1][0] for _, rows in training.values())
    if common_end <= common_start:
        return []

    width = (common_end - common_start + 1) / folds
    windows = []
    for fold in range(folds):
        fold_start = common_start + fold * width
        fold_end = common_end if fold == folds - 1 else common_start + (fold + 1) * width
        prepared, starts = {}, {}
        for symbol, (market, rows) in training.items():
            start = next((i for i, row in enumerate(rows) if row[0] >= fold_start), len(rows))
            end = next((i for i, row in enumerate(rows) if row[0] > fold_end), len(rows))
            if start < 220 or end - start < strategy.MIN_CANDLES:
                continue
            prepared[symbol] = (market, rows[:end])
            starts[symbol] = start
        if prepared:
            windows.append((prepared, starts))
    return windows


def _fold_quality(result):
    """Return trade-level quality metrics for a training validation fold."""
    trades = result.get("islemler", [])
    pnls = [trade.get("pnl", 0.0) for trade in trades]
    wins = [pnl for pnl in pnls if pnl > 0]
    losses = [-pnl for pnl in pnls if pnl < 0]
    gross_profit = sum(wins)
    gross_loss = sum(losses)
    profit_factor = gross_profit / gross_loss if gross_loss else (float("inf") if gross_profit else 0.0)
    return {
        "trades": len(pnls),
        "win_rate": 100.0 * len(wins) / len(pnls) if pnls else 0.0,
        "profit_factor": profit_factor,
        "expectancy": sum(pnls) / len(pnls) if pnls else 0.0,
    }


def _robust_diagnostics(results):
    """Explain exactly why a candidate passed or failed the robustness gate."""
    returns = [r.get("getiri", 0.0) for r in results]
    drawdowns = [r.get("en_buyuk_dusus_%", 0.0) for r in results]
    trades = [r.get("islem", 0) for r in results]
    total_trades = sum(trades)
    median_return = sorted(returns)[len(returns) // 2] if returns else 0.0
    worst_drawdown = max(drawdowns, default=0.0)
    losing_folds = sum(value <= 0 for value in returns)
    fold_quality = [_fold_quality(result) for result in results]
    reasons = []
    if len(results) != WALK_FORWARD_FOLDS:
        reasons.append(f"3 dogrulama penceresi gerekli; bulunan {len(results)}")
    if total_trades < 3:
        reasons.append(f"toplam islem {total_trades}; en az 3 gerekli")
    if median_return <= 0:
        reasons.append(f"medyan getiri {median_return:+.2f}% pozitif degil")
    if losing_folds > 1:
        reasons.append(f"{losing_folds}/3 pencere zararli; en fazla 1 olabilir")
    score = median_return - 0.5 * worst_drawdown - 1.5 * losing_folds
    if score <= 0:
        reasons.append(f"dayaniklilik puani {score:+.2f}; sifirdan buyuk olmali")
    return {"folds": len(results), "trades": total_trades, "returns": returns,
            "drawdowns": drawdowns, "median_return": median_return,
            "worst_drawdown": worst_drawdown, "losing_folds": losing_folds,
            "score": score, "reasons": reasons,
            "fold_quality": fold_quality}


def _robust_score(results):
    """Return a score only when all explicit robustness checks pass."""
    diagnostic = _robust_diagnostics(results)
    return diagnostic["score"] if not diagnostic["reasons"] else float("-inf")


def evaluate_portfolio(data, name, seconds, part, cfg=CONFIG,
                       atr_stop=2.0, reward_ratio=2.0):
    prepared, starts = portfolio_data(data, seconds, part)
    if not prepared:
        return None
    # Keep the same daily/total risk limits used by the live paper bot.
    # Disabling the drawdown lock here makes validation unrealistically permissive.
    run_cfg = replace(cfg, strategy=name, timeframe_seconds=seconds,
                      atr_stop=atr_stop, reward_ratio=reward_ratio)
    result = portfolio_backtester.run(prepared, run_cfg, starts)
    result["sembol_sayisi"] = len(prepared)
    return result


def validate_candidate(data, name, seconds, cfg=CONFIG,
                       atr_stop=2.0, reward_ratio=2.0):
    """Evaluate one strategy/risk profile on three training-only folds."""
    # Preserve the configured live-paper drawdown lock during validation.
    run_cfg = replace(cfg, strategy=name, timeframe_seconds=seconds,
                      atr_stop=atr_stop, reward_ratio=reward_ratio)
    results = [portfolio_backtester.run(prepared, run_cfg, starts)
               for prepared, starts in _training_folds(data, seconds)]
    return results


def choose(data):
    """Choose by walk-forward robustness and retain rejection evidence."""
    scores, diagnostics_by_candidate = {}, {}
    for name in strategy.NAMES:
        for seconds in TIMEFRAMES:
            for atr_stop, reward_ratio in RISK_REWARD_GRID:
                folds = validate_candidate(data, name, seconds,
                                           atr_stop=atr_stop,
                                           reward_ratio=reward_ratio)
                key = (name, seconds, atr_stop, reward_ratio)
                diagnostic = _robust_diagnostics(folds)
                diagnostics_by_candidate[key] = diagnostic
                scores[key] = (diagnostic["score"] if not diagnostic["reasons"]
                               else float("-inf"))
    return max(scores, key=scores.get), scores, diagnostics_by_candidate



def _trade_diagnostics(trades, limit=5):
    """Audit exit causes, symbol quality, and losses beyond planned stop risk."""
    if not trades:
        return ["Islem detayi: kapanmis islem yok."]
    reason_totals = {}
    symbol_totals = {}
    gap_trades = []
    for trade in trades:
        reason = trade.get("reason", "BILINMIYOR")
        stats = reason_totals.setdefault(reason, {"count": 0, "pnl": 0.0})
        stats["count"] += 1
        stats["pnl"] += trade.get("pnl", 0.0)
        symbol = trade.get("symbol", "?")
        item = symbol_totals.setdefault(symbol, {"count": 0, "wins": 0, "pnl": 0.0})
        item["count"] += 1
        item["wins"] += trade.get("pnl", 0.0) > 0
        item["pnl"] += trade.get("pnl", 0.0)
        if trade.get("reason") == "STOP" and trade.get("stop_gap_pct", 0.0) > 0:
            gap_trades.append(trade)
    lines = ["Cikis nedenine gore net K/Z:"]
    for reason, stats in sorted(reason_totals.items()):
        lines.append(f"  {reason}: {stats['count']} islem | {stats['pnl']:+.2f} USD")
    lines.append("Sembol bazinda isabet ve net K/Z:")
    for symbol, stats in sorted(symbol_totals.items(), key=lambda pair: pair[1]["pnl"]):
        win_rate = 100 * stats["wins"] / stats["count"]
        lines.append(f"  {symbol}: {stats['wins']}/{stats['count']} kazanan (%{win_rate:.1f}) | {stats['pnl']:+.2f} USD")
    gap_pnl = sum(trade.get("pnl", 0.0) for trade in gap_trades)
    lines.append(f"Stop seviyesinin altinda acilis kaynakli kayip: {len(gap_trades)} islem | {gap_pnl:+.2f} USD")
    for trade in sorted(gap_trades, key=lambda item: item.get("stop_gap_pct", 0.0), reverse=True)[:limit]:
        lines.append(f"  {trade.get('symbol', '?')} | stop asimi %{trade.get('stop_gap_pct', 0.0):.2f} | K/Z {trade.get('pnl', 0.0):+.2f} USD | {trade.get('realized_r', 0.0):+.2f}R")
    worst = sorted(trades, key=lambda trade: trade.get("pnl", 0.0))[:limit]
    best = sorted(trades, key=lambda trade: trade.get("pnl", 0.0), reverse=True)[:limit]
    lines.append(f"En buyuk {len(worst)} zarar:")
    for trade in worst:
        lines.append(f"  {trade.get('symbol', '?')} | {trade.get('reason', '?')} | {trade.get('pnl', 0.0):+.2f} USD")
    lines.append(f"En buyuk {len(best)} kar:")
    for trade in best:
        lines.append(f"  {trade.get('symbol', '?')} | {trade.get('reason', '?')} | {trade.get('pnl', 0.0):+.2f} USD")
    # Full ledger: the broker already preserves every closed trade. Keep the
    # complete evidence in the artifact instead of hiding all but the top five.
    ordered = sorted(trades, key=lambda trade: (trade.get("opened", 0), trade.get("symbol", "")))
    gross_profit = sum(max(0.0, trade.get("pnl", 0.0)) for trade in trades)
    gross_loss = -sum(min(0.0, trade.get("pnl", 0.0)) for trade in trades)
    planned_total = sum(trade.get("planned_risk", 0.0) for trade in trades)
    realized_r_total = sum(trade.get("realized_r", 0.0) for trade in trades)
    lines += [
        "TUM ISLEMLER - TAM DENETIM DEFTERI",
        f"Brut kar: {gross_profit:.2f} USD | Brut zarar: {gross_loss:.2f} USD | "
        f"Profit Factor: {gross_profit / gross_loss:.3f}" if gross_loss else
        f"Brut kar: {gross_profit:.2f} USD | Brut zarar: 0.00 USD | Profit Factor: sonsuz",
        f"Toplam planlanan risk: {planned_total:.2f} USD | "
        f"Gerceklesen R toplami: {realized_r_total:+.3f}R",
        "No | Sembol | Acilis(epoch) | Kapanis(epoch) | Cikis | Giris | Cikis fiyati | "
        "Stop | Hedef | Miktar | Plan risk | Gercek R | Net K/Z"
    ]
    for index, trade in enumerate(ordered, 1):
        lines.append(
            f"{index:02d} | {trade.get('symbol', '?')} | {trade.get('opened', 0)} | "
            f"{trade.get('closed', 0)} | {trade.get('reason', '?')} | "
            f"{trade.get('entry', 0.0):.6f} | {trade.get('exit', 0.0):.6f} | "
            f"{trade.get('stop', 0.0):.6f} | {trade.get('target', 0.0):.6f} | "
            f"{trade.get('qty', 0.0):.6f} | {trade.get('planned_risk', 0.0):.4f} USD | "
            f"{trade.get('realized_r', 0.0):+.3f}R | {trade.get('pnl', 0.0):+.4f} USD"
        )
    return lines


def report(data):
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    (name, seconds, atr_stop, reward_ratio), scores, diagnostics_by_candidate = choose(data)
    lines = ["", "EGITIM bolumu: 3 kronolojik dogrulama penceresi",
             "Adaylar: strateji + zaman dilimi + ATR stop + risk/getiri hedefi"]
    for (n, t, stop, target), value in sorted(scores.items(), key=lambda x: -x[1]):
        shown = f"{value:+.2f}" if math.isfinite(value) else "elenmis"
        lines.append(f"  {n:9} {t // 3600}s stop {stop:.1f} ATR hedef {target:.1f}R puan: {shown}")
    if not math.isfinite(scores[name, seconds, atr_stop, reward_ratio]):
        lines += ["", "ADAY ELEME RAPORU (3 kronolojik egitim penceresi):"]
        for key, diag in sorted(diagnostics_by_candidate.items()):
            n, timeframe, stop, target = key
            folds = " | ".join(
                f"P{i + 1}: {ret:+.2f}% DD {dd:.2f}% "
                f"islem {quality['trades']} isabet %{quality['win_rate']:.1f} "
                f"PF {quality['profit_factor']:.2f}"
                if math.isfinite(quality["profit_factor"]) else
                f"P{i + 1}: {ret:+.2f}% DD {dd:.2f}% "
                f"islem {quality['trades']} isabet %{quality['win_rate']:.1f} PF sonsuz"
                for i, (ret, dd, quality) in enumerate(zip(
                    diag["returns"], diag["drawdowns"], diag["fold_quality"]))
            ) or "Pencere metrikleri olusmadi"
            reason_text = "; ".join(diag["reasons"]) or "elenmedi"
            lines.append(
                f"  {n} {timeframe // 3600}s stop {stop:.1f} hedef {target:.1f}R: "
                f"{diag['trades']} islem | medyan {diag['median_return']:+.2f}% | "
                f"en yuksek DD {diag['worst_drawdown']:.2f}% | zararli pencere "
                f"{diag['losing_folds']} | {folds} | neden: {reason_text}"
            )
        lines += ["", "Dogrulanan veri sembolleri: " + ", ".join(sorted(data)),
                  "SONUC: GUVENILIR ADAY YOK. Gercek parayla kullanmayin."]
        return "\n".join(lines)

    folds = validate_candidate(data, name, seconds,
                               atr_stop=atr_stop, reward_ratio=reward_ratio)
    lines += ["", f"SECILEN: {name} {seconds // 3600} saat | stop {atr_stop:.1f} ATR | hedef {reward_ratio:.1f}R",
              "Dogrulama pencereleri (her biri ayri 1.000 USD sanal portfoy):"]
    for i, fold in enumerate(folds, 1):
        quality = _fold_quality(fold)
        pf = f"{quality['profit_factor']:.2f}" if math.isfinite(quality["profit_factor"]) else "sonsuz"
        lines.append(
            f"  Pencere {i}: {fold['getiri']:+.2f}% | dusus {fold['en_buyuk_dusus_%']:.2f}% "
            f"| islem {quality['trades']} | isabet %{quality['win_rate']:.1f} "
            f"| PF {pf} | islem basi {quality['expectancy']:+.2f} USD"
        )
    result = evaluate_portfolio(data, name, seconds, "test",
                                atr_stop=atr_stop, reward_ratio=reward_ratio)
    if result is None:
        return "\n".join(lines + ["", "TEST bolumu: yetersiz veri.", "SONUC: DEGERLENDIRILEMEDI."])
    lines += [
        "", "SON TEST (secimde kullanilmadi) - TEK ORTAK 1.000 USD PORTFOY",
        f"Varlik sayisi: {result['sembol_sayisi']}",
        f"Bot son bakiye: {result['son_bakiye']:.2f} USD ({result['getiri']:+.2f}%)",
        f"Esit agirlikli al-tut: {result['al_tut_bakiye']:.2f} USD ({result['al_tut_getiri']:+.2f}%)",
        f"Islem: {result['islem']} | Kazanma: {result['kazanma_%']:.1f}% | En buyuk dusus: {result['en_buyuk_dusus_%']:.2f}%",
        f"En fazla ayni anda acik pozisyon: {result['max_acik_pozisyon']}",
        "", "Sembol bazinda kapanmis islemlerin net K/Z katkisi:"
    ]
    for symbol, pnl in sorted(result["sembol_pnl"].items()):
        lines.append(f"  {symbol:10} {pnl:+.2f} USD")
    lines += ["", "ISLEM SEVIYESINDE ZARAR/KAR INCELEMESI:"]
    lines += _trade_diagnostics(result.get("islemler", []))
    # Paired ablation: identical candles, configuration and shared-cash rules;
    # only the preventive sentinel differs.
    prepared, starts = portfolio_data(data, seconds, "test")
    paired_cfg = __import__("dataclasses").replace(
        CONFIG, strategy=name, timeframe_seconds=seconds,
        atr_stop=atr_stop, reward_ratio=reward_ratio)
    with_guard = portfolio_backtester.run(prepared, paired_cfg, starts,
                                          use_preventive_stop=True)
    without_guard = portfolio_backtester.run(prepared, paired_cfg, starts,
                                             use_preventive_stop=False)
    guarded_trades = with_guard.get("islemler", [])
    baseline_trades = without_guard.get("islemler", [])
    baseline_by_key = {(t["symbol"], t["opened"]): t for t in baseline_trades}
    early = [t for t in guarded_trades if t.get("reason") == "ONLEYICI_STOP"]
    missed_winners = [t for t in early
                      if baseline_by_key.get((t["symbol"], t["opened"]), {}).get("pnl", 0) > 0]
    lines += [
        "", "ONLEYICI STOP A/B TESTI (ayni veri ve ayni ayarlar)",
        f"  Stop ACIK : {with_guard['son_bakiye']:.2f} USD | {with_guard['getiri']:+.2f}% | dusus {with_guard['en_buyuk_dusus_%']:.2f}% | {with_guard['islem']} islem",
        f"  Stop KAPALI: {without_guard['son_bakiye']:.2f} USD | {without_guard['getiri']:+.2f}% | dusus {without_guard['en_buyuk_dusus_%']:.2f}% | {without_guard['islem']} islem",
        f"  Erken cikis sayisi: {len(early)} | erken cikis net K/Z: {sum(t['pnl'] for t in early):+.2f} USD",
        f"  Sonradan kazanan olabilecek erken kapatilan islem: {len(missed_winners)}",
        f"  Bu islemlerin stop kapali senaryodaki toplam K/Z'si: {sum(baseline_by_key[(t['symbol'], t['opened'])]['pnl'] for t in missed_winners):+.2f} USD",
        f"  Getiri farki (acik - kapali): {with_guard['getiri'] - without_guard['getiri']:+.2f} puan",
        f"  Maks dusus farki (acik - kapali): {with_guard['en_buyuk_dusus_%'] - without_guard['en_buyuk_dusus_%']:+.2f} puan",
    ]
    limit = CONFIG.max_total_drawdown * 100
    if (result["getiri"] > 0 and result["getiri"] > result["al_tut_getiri"]
            and result["en_buyuk_dusus_%"] < limit and result["islem"] > 0):
        lines.append("SONUC: Test bolumunde olumlu. Kanit DEGILDIR; uzun sure sanal izleme gerekir.")
    else:
        lines.append("SONUC: BASARISIZ. Gercek parayla kullanmayin.")
    lines.append(f'config.py icin: strategy = "{name}", timeframe_seconds = {seconds}, atr_stop = {atr_stop}, reward_ratio = {reward_ratio}')
    return "\n".join(lines)
