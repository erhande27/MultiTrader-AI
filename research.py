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
TIMEFRAMES = (14400,)
WALK_FORWARD_FOLDS = 3
# Small, pre-declared grid. Tuning stays inside training folds; final holdout is untouched.
RISK_REWARD_GRID = ((2.5, 2.0),)
CANDIDATE_STRATEGIES = ("breakout",)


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


def _robust_rejection_reasons(results):
    """Explain exactly why a three-fold candidate failed the robustness gate."""
    reasons = []
    if len(results) != WALK_FORWARD_FOLDS:
        reasons.append(f"3 pencere gerekli; {len(results)} pencere olustu")
    total_trades = sum(r.get("islem", 0) for r in results)
    if total_trades < 3:
        reasons.append(f"Toplam islem sayisi yetersiz: {total_trades} (en az 3)")

    # A window with zero trades is neutral, not a losing window. Evaluate
    # return consistency only across windows in which the strategy traded.
    active = [r for r in results if r.get("islem", 0) > 0]
    if not active:
        reasons.append("Hicbir dogrulama penceresinde islem acilmadi")
    if active:
        returns = [r.get("getiri", 0.0) for r in active]
        median_return = sorted(returns)[len(returns) // 2]
        losing_folds = sum(value <= 0 for value in returns)
        worst_drawdown = max(r.get("en_buyuk_dusus_%", 0.0) for r in active)
        if median_return <= 0:
            reasons.append(f"Islem yapilan pencerelerin medyan getirisi pozitif degil: %{median_return:.2f}")
        if losing_folds > 1:
            reasons.append(f"Zarar eden islemli pencere sayisi fazla: {losing_folds}/{len(active)}")
        score = median_return - 0.5 * worst_drawdown - 1.5 * losing_folds
        if median_return > 0 and losing_folds <= 1 and score <= 0:
            reasons.append(
                f"Risk ayarli dayaniklilik puani sifir veya negatif: {score:.2f} "
                f"(medyan %{median_return:.2f}, en yuksek dusus %{worst_drawdown:.2f}, "
                f"zararli islemli pencere {losing_folds})"
            )
    return reasons


def _robust_score(results):
    """Reward repeatable returns; penalize drawdown and losing validation windows."""
    if _robust_rejection_reasons(results):
        return float("-inf")
    active = [r for r in results if r.get("islem", 0) > 0]
    returns = sorted(r["getiri"] for r in active)
    median_return = returns[len(returns) // 2]
    worst_drawdown = max(r["en_buyuk_dusus_%"] for r in active)
    losing_folds = sum(r["getiri"] <= 0 for r in active)
    score = median_return - 0.5 * worst_drawdown - 1.5 * losing_folds
    # A candidate with a non-positive robustness score is not deployable,
    # even when it is merely the least-bad member of the search grid.
    return score if score > 0 else float("-inf")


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


def _evaluate_candidates(data):
    """Evaluate every predeclared candidate once on the same chronological folds."""
    scores, fold_results = {}, {}
    for name in CANDIDATE_STRATEGIES:
        for seconds in TIMEFRAMES:
            for atr_stop, reward_ratio in RISK_REWARD_GRID:
                key = (name, seconds, atr_stop, reward_ratio)
                folds = validate_candidate(data, name, seconds,
                                           atr_stop=atr_stop,
                                           reward_ratio=reward_ratio)
                fold_results[key] = folds
                scores[key] = _robust_score(folds)
    return scores, fold_results


def choose(data):
    """Choose by walk-forward robustness, never by the final holdout."""
    scores, _ = _evaluate_candidates(data)
    return max(scores, key=scores.get), scores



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
    return lines


def report(data):
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    scores, all_folds = _evaluate_candidates(data)
    best_key = max(scores, key=scores.get)
    has_valid_candidate = math.isfinite(scores[best_key])
    if has_valid_candidate:
        name, seconds, atr_stop, reward_ratio = best_key
    else:
        # No candidate passed. Pick the most active candidate for diagnostics only;
        # this is explicitly not a strategy selection or deployment recommendation.
        def diagnostic_rank(item):
            key, folds = item
            active = [f for f in folds if f.get("islem", 0) > 0]
            trade_count = sum(f.get("islem", 0) for f in folds)
            median_return = sorted(f.get("getiri", 0.0) for f in active)[len(active) // 2] if active else float("-inf")
            return (len(active), trade_count, median_return)
        name, seconds, atr_stop, reward_ratio = max(all_folds.items(), key=diagnostic_rank)[0]

    lines = ["", "EGITIM bolumu: 3 kronolojik dogrulama penceresi",
             "Adaylar: strateji + zaman dilimi + ATR stop + risk/getiri hedefi",
             "Aday karsilastirmasi (islem yapilmayan pencere zarar sayilmaz):"]
    for (n, t, stop, target), value in sorted(scores.items(), key=lambda x: -x[1]):
        shown = f"{value:+.2f}" if math.isfinite(value) else "elenmis"
        candidate_folds = all_folds[(n, t, stop, target)]
        trade_count = sum(f.get("islem", 0) for f in candidate_folds)
        active_windows = sum(f.get("islem", 0) > 0 for f in candidate_folds)
        lines.append(
            f"  {n:9} {t // 3600}s stop {stop:.1f} ATR hedef {target:.1f}R "
            f"puan: {shown} | islem {trade_count} | islemli pencere {active_windows}/3"
        )
    if not has_valid_candidate:
        lines += ["", "TUM ADAYLARIN ELENME NEDENLERI:"]
        for (n, t, stop, target), candidate_folds in sorted(all_folds.items()):
            reasons = _robust_rejection_reasons(candidate_folds)
            fold_summary = ", ".join(
                f"{i + 1}. pencere %{fold.get('getiri', 0.0):+.2f}/{fold.get('islem', 0)} islem"
                for i, fold in enumerate(candidate_folds)
            ) or "pencere verisi yok"
            lines.append(
                f"  {n} {t // 3600}s stop {stop:.1f} ATR: "
                f"{'; '.join(reasons) if reasons else 'risk ayarli puan sifir veya negatif'} "
                f"| {fold_summary}"
            )
    folds = all_folds[(name, seconds, atr_stop, reward_ratio)]
    lines += ["", f"ADAY INCELEMESI: {name} {seconds // 3600} saat | stop {atr_stop:.1f} ATR | hedef {reward_ratio:.1f}R",
              "Uc kronolojik dogrulama penceresi (her biri ayri 1.000 USD sanal portfoy):"]
    for i, fold in enumerate(folds, 1):
        if fold.get("islem", 0) > 0:
            trade_text = f"islem {fold['islem']} | kazanma {fold.get('kazanma_%', 0.0):.1f}%"
        else:
            trade_text = "islem yok (zarar olarak sayilmadi)"
        lines.append(
            f"  Pencere {i}: getiri {fold['getiri']:+.2f}% | "
            f"maks. dusus {fold['en_buyuk_dusus_%']:.2f}% | "
            f"{trade_text} | risk kilidi {'EVET' if fold.get('kilitlendi') else 'hayir'}"
        )
    if not has_valid_candidate:
        lines += ["", f"EN AKTIF ADAYIN INCELEMESI (SADECE TESHIS; KAZANAN DEGIL): {name} {seconds // 3600} saat | stop {atr_stop:.1f} ATR | hedef {reward_ratio:.1f}R"]
        reasons = _robust_rejection_reasons(folds)
        lines += [f"  - {reason}" for reason in reasons] or ["  - Dayaniklilik puani sifir veya negatif."]
        # Rejected candidates still need fold-level trade evidence for diagnosis.
        # This is reporting only: scoring, stops, sizing, and risk limits stay unchanged.
        for i, fold in enumerate(folds, 1):
            lines += ["", f"PENCERE {i} ISLEM BAZINDA DENETIM:"]
            lines += _trade_diagnostics(fold.get("islemler", []), limit=10)
        return "\n".join(lines + ["", "Dogrulanan veri sembolleri: " + ", ".join(sorted(data)), "SONUC: GUVENILIR ADAY YOK. Gercek parayla kullanmayin."])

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
    limit = CONFIG.max_total_drawdown * 100
    if (result["getiri"] > 0 and result["getiri"] > result["al_tut_getiri"]
            and result["en_buyuk_dusus_%"] < limit and result["islem"] > 0):
        lines.append("SONUC: Test bolumunde olumlu. Kanit DEGILDIR; uzun sure sanal izleme gerekir.")
    else:
        lines.append("SONUC: BASARISIZ. Gercek parayla kullanmayin.")
    lines.append(f'config.py icin: strategy = "{name}", timeframe_seconds = {seconds}, atr_stop = {atr_stop}, reward_ratio = {reward_ratio}')
    return "\n".join(lines)