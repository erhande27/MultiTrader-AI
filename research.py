"""
Robust strategy selection using three chronological folds inside the training window.
The final holdout remains untouched until the selected candidate is evaluated once.
All validation folds are measured from one continuous shared-cash paper portfolio.
"""
from dataclasses import replace
from datetime import datetime, timezone
import math

import market_data
import portfolio_backtester
import strategy
from config import CONFIG

TRAIN = 0.6
TIMEFRAMES = (3600, 14400)
WALK_FORWARD_FOLDS = 3
RISK_REWARD_GRID = ((1.5, 2.0), (2.0, 2.0), (2.5, 2.0),
                    (2.0, 2.5), (2.0, 3.0), (2.5, 3.0))


def split_indices(rows, cut_time, seconds):
    """Exclude the candle crossing the shared calendar split from both parts."""
    train_end = next((i for i, row in enumerate(rows)
                      if row[0] + seconds > cut_time), len(rows))
    test_start = next((i for i, row in enumerate(rows)
                       if row[0] >= cut_time), len(rows))
    return train_end, test_start


def portfolio_data(data, seconds, part):
    """Split every asset on one common calendar interval and timestamp."""
    resampled = {}
    for symbol, (market, candles) in data.items():
        if len(candles) < 500:
            continue
        rows = market_data.resample(candles, seconds, market=market)
        if len(rows) >= strategy.MIN_CANDLES:
            resampled[symbol] = (market, rows)

    if not resampled:
        return {}, {}

    # Only the overlapping calendar interval can be compared fairly.
    common_start = max(rows[0][0] for _, rows in resampled.values())
    common_end = min(rows[-1][0] for _, rows in resampled.values())
    if common_end <= common_start:
        return {}, {}
    cut_time = common_start + (common_end - common_start) * TRAIN

    prepared, starts = {}, {}
    for symbol, (market, rows) in resampled.items():
        # Keep pre-overlap candles only as indicator warm-up; clip all traded
        # observations to the same shared end date.
        rows = [row for row in rows if row[0] <= common_end]
        train_end, test_start = split_indices(rows, cut_time, seconds)
        if part == "train":
            selected, start = rows[:train_end], 0
        elif part == "test":
            selected, start = rows[:train_end] + rows[test_start:], train_end
        else:
            raise ValueError("part must be 'train' or 'test'")
        if len(selected) - start < strategy.MIN_CANDLES:
            continue
        prepared[symbol] = (market, selected)
        starts[symbol] = start
    return prepared, starts


def _hourly_execution_data(data, prepared, starts, seconds):
    """Align raw hourly execution candles to each prepared strategy window."""
    execution = {}
    for symbol, (_, strategy_rows) in prepared.items():
        start_index = starts.get(symbol, 0)
        if start_index >= len(strategy_rows):
            continue
        start_time = strategy_rows[start_index][0]
        end_time = strategy_rows[-1][0] + seconds
        raw = data[symbol][1]
        selected = [row for row in raw if start_time <= row[0] < end_time]
        if selected:
            execution[symbol] = selected
    return execution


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


def _robust_score(results):
    """Reward repeatable returns; penalize drawdown and losing validation windows."""
    if len(results) != WALK_FORWARD_FOLDS or sum(r["islem"] for r in results) < 3:
        return float("-inf")
    returns = sorted(r["getiri"] for r in results)
    median_return = returns[len(returns) // 2]
    worst_drawdown = max(r["en_buyuk_dusus_%"] for r in results)
    losing_folds = sum(r["getiri"] <= 0 for r in results)
    if median_return <= 0 or losing_folds > 1:
        return float("-inf")
    score = median_return - 0.5 * worst_drawdown - 1.5 * losing_folds
    return score if score > 0 else float("-inf")


def evaluate_portfolio(data, name, seconds, part, cfg=CONFIG,
                       atr_stop=2.0, reward_ratio=2.0):
    prepared, starts = portfolio_data(data, seconds, part)
    if not prepared:
        return None
    run_cfg = replace(cfg, strategy=name, timeframe_seconds=seconds,
                      atr_stop=atr_stop, reward_ratio=reward_ratio)
    execution = _hourly_execution_data(data, prepared, starts, seconds)
    result = portfolio_backtester.run(
        prepared, run_cfg, starts, execution_data=execution
    )
    result["sembol_sayisi"] = len(prepared)
    return result


def _shared_fold_metrics(result, boundaries, starting_capital):
    """Measure chronological folds from one continuous equity curve."""
    points = result.get("equity_curve", [])

    def before(timestamp):
        values = [equity for stamp, equity in points
                  if stamp is not None and stamp < timestamp]
        return values[-1] if values else starting_capital

    def through(timestamp):
        values = [equity for stamp, equity in points
                  if stamp is not None and stamp <= timestamp]
        return values[-1] if values else starting_capital

    trades = result.get("islemler", [])
    folds = []
    for start, end in boundaries:
        start_equity = before(start)
        end_equity = through(end)
        curve = [start_equity] + [equity for stamp, equity in points
                                  if stamp is not None and start <= stamp <= end]
        peak, drawdown = start_equity, 0.0
        for equity in curve:
            peak = max(peak, equity)
            if peak > 0:
                drawdown = max(drawdown, (peak - equity) / peak)
        opened = sum(start <= trade.get("opened", -1) <= end for trade in trades)
        folds.append({
            "son_bakiye": end_equity,
            "getiri": (end_equity / start_equity - 1) * 100 if start_equity > 0 else -100.0,
            "en_buyuk_dusus_%": round(drawdown * 100, 2),
            "islem": opened,
            "baslangic_bakiye": start_equity,
            "bitis_bakiye": end_equity,
            "ortak_hesap": True,
        })
    return folds


def validate_candidate(data, name, seconds, cfg=CONFIG,
                       atr_stop=2.0, reward_ratio=2.0):
    """Validate three folds on one uninterrupted shared-cash account."""
    training, _ = portfolio_data(data, seconds, "train")
    training = {s: (m, rows) for s, (m, rows) in training.items() if len(rows) > 220}
    if not training:
        return []

    common_start = max(rows[220][0] for _, rows in training.values())
    common_end = min(rows[-1][0] for _, rows in training.values())
    if common_end <= common_start:
        return []

    prepared, starts = {}, {}
    for symbol, (market, rows) in training.items():
        clipped = [row for row in rows if row[0] <= common_end]
        start = next((i for i, row in enumerate(clipped) if row[0] >= common_start), len(clipped))
        if len(clipped) - start < strategy.MIN_CANDLES:
            continue
        prepared[symbol] = (market, clipped)
        starts[symbol] = start
    if not prepared:
        return []

    # Keep the shared calendar boundary fixed. Each market may have its
    # next tradable candle later (for example, a stock after the close), but
    # none may begin trading before this common boundary.
    common_end = min(rows[-1][0] for _, rows in prepared.values())
    if common_end <= common_start:
        return []
    width = (common_end - common_start + 1) / WALK_FORWARD_FOLDS
    boundaries = []
    for fold in range(WALK_FORWARD_FOLDS):
        start = int(common_start + fold * width)
        end = common_end if fold == WALK_FORWARD_FOLDS - 1 else int(common_start + (fold + 1) * width) - 1
        boundaries.append((start, end))

    run_cfg = replace(cfg, strategy=name, timeframe_seconds=seconds,
                      atr_stop=atr_stop, reward_ratio=reward_ratio)
    execution = _hourly_execution_data(data, prepared, starts, seconds)
    result = portfolio_backtester.run(prepared, run_cfg, starts, execution_data=execution)
    return _shared_fold_metrics(result, boundaries, run_cfg.starting_capital)

def choose(data):
    """Choose by walk-forward robustness, never by the final holdout."""
    scores = {}
    for name in strategy.NAMES:
        for seconds in TIMEFRAMES:
            for atr_stop, reward_ratio in RISK_REWARD_GRID:
                folds = validate_candidate(data, name, seconds,
                                           atr_stop=atr_stop,
                                           reward_ratio=reward_ratio)
                scores[name, seconds, atr_stop, reward_ratio] = _robust_score(folds)
    return max(scores, key=scores.get), scores


def _trade_diagnostics(trades, limit=5):
    """Audit exit causes, symbol quality, and losses beyond planned stop risk."""
    if not trades:
        return ["Islem detayi: kapanmis islem yok."]
    reason_totals, symbol_totals, gap_trades = {}, {}, []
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
    lines.append(f"En buyuk {len(worst)} zarar - islem seviyesi denetim:")
    for trade in worst:
        lines.append(
            f"  {trade.get('symbol', '?')} | {trade.get('reason', '?')} | "
            f"{trade.get('pnl', 0.0):+.2f} USD | "
            f"R {trade.get('realized_r', 0.0):+.2f} | "
            f"planlanan risk {trade.get('planned_risk', 0.0):.2f} USD | "
            f"gap stres riski {trade.get('gap_stress_risk', 0.0):.2f} USD | "
            f"giris {trade.get('entry', 0.0):.6f} | cikis {trade.get('exit', 0.0):.6f} | "
            f"stop {trade.get('stop', 0.0):.6f} | hedef {trade.get('target', 0.0):.6f} | "
            f"acilis {trade.get('opened', '?')} | kapanis {trade.get('closed', '?')}"
        )
    if gap_trades:
        focus = max(gap_trades, key=lambda item: item.get("stop_gap_pct", 0.0))
        path = focus.get("hourly_path", [])
        lines.append(f"Saatlik mum izi ({focus.get('symbol', '?')}, son {min(12, len(path))} mum):")
        for candle in path[-12:]:
            stamp = datetime.fromtimestamp(candle[0], timezone.utc).isoformat()
            lines.append(
                f"  {stamp} O:{candle[1]:.4f} H:{candle[2]:.4f} "
                f"L:{candle[3]:.4f} C:{candle[4]:.4f}"
            )
    lines.append(f"En buyuk {len(best)} kar:")
    for trade in best:
        lines.append(
            f"  {trade.get('symbol', '?')} | {trade.get('reason', '?')} | "
            f"{trade.get('pnl', 0.0):+.2f} USD | "
            f"R {trade.get('realized_r', 0.0):+.2f} | "
            f"giris {trade.get('entry', 0.0):.6f} | cikis {trade.get('exit', 0.0):.6f} | "
            f"acilis {trade.get('opened', '?')} | kapanis {trade.get('closed', '?')}"
        )
    return lines


def report(data):
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    (name, seconds, atr_stop, reward_ratio), scores = choose(data)
    lines = ["", "EGITIM bolumu: 3 kronolojik dogrulama penceresi",
             "Adaylar: strateji + zaman dilimi + ATR stop + risk/getiri hedefi"]
    for (n, t, stop, target), value in sorted(scores.items(), key=lambda x: -x[1]):
        shown = f"{value:+.2f}" if math.isfinite(value) else "elenmis"
        lines.append(f"  {n:18} {t // 3600}s stop {stop:.1f} ATR hedef {target:.1f}R puan: {shown}")
    if not math.isfinite(scores[name, seconds, atr_stop, reward_ratio]):
        return "\n".join(lines + ["", "Dogrulanan veri sembolleri: " + ", ".join(sorted(data)),
                                   "SONUC: GUVENILIR ADAY YOK. Gercek parayla kullanmayin."])

    folds = validate_candidate(data, name, seconds,
                               atr_stop=atr_stop, reward_ratio=reward_ratio)
    lines += ["", f"SECILEN: {name} {seconds // 3600} saat | stop {atr_stop:.1f} ATR | hedef {reward_ratio:.1f}R",
              "Dogrulama pencereleri (tek 1.000 USD hesap; bakiye ve pozisyonlar pencereler arasinda tasinir):"]
    for i, fold in enumerate(folds, 1):
        lines.append(f"  Pencere {i}: {fold['baslangic_bakiye']:.2f} -> {fold['bitis_bakiye']:.2f} USD | {fold['getiri']:+.2f}% | dusus {fold['en_buyuk_dusus_%']:.2f}% | acilan islem {fold['islem']}")
    result = evaluate_portfolio(data, name, seconds, "test",
                                atr_stop=atr_stop, reward_ratio=reward_ratio)
    if result is None:
        return "\n".join(lines + ["", "TEST bolumu: yetersiz veri.", "SONUC: DEGERLENDIRILEMEDI."])
    lines += ["", "SON TEST (secimde kullanilmadi) - TEK ORTAK 1.000 USD PORTFOY",
              f"Varlik sayisi: {result['sembol_sayisi']}",
              f"Bot son bakiye: {result['son_bakiye']:.2f} USD ({result['getiri']:+.2f}%)",
              f"Esit agirlikli al-tut: {result['al_tut_bakiye']:.2f} USD ({result['al_tut_getiri']:+.2f}%)",
              f"Islem: {result['islem']} | Kazanma: {result['kazanma_%']:.1f}% | En buyuk dusus: {result['en_buyuk_dusus_%']:.2f}%",
              f"En fazla ayni anda acik pozisyon: {result['max_acik_pozisyon']}",
              "", "Sembol bazinda kapanmis islemlerin net K/Z katkisi:"]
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
