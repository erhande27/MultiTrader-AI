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
LAST_DIAGNOSTICS = {}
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


def portfolio_data(data, seconds, part):
    prepared, starts = {}, {}
    for symbol, (market, candles) in data.items():
        if len(candles) < 500:
            continue
        cut_time = candles[int(len(candles) * TRAIN)][0]
        rows = market_data.resample(candles, seconds, market)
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


def _rejection_reason(results):
    """Explain why a walk-forward candidate did not pass the robustness gate."""
    if len(results) != WALK_FORWARD_FOLDS:
        return f"dogrulama penceresi eksik ({len(results)}/{WALK_FORWARD_FOLDS})"
    total_trades = sum(r["islem"] for r in results)
    if total_trades < 3:
        return f"yetersiz islem ({total_trades}/3)"
    returns = sorted(r["getiri"] for r in results)
    median_return = returns[len(returns) // 2]
    losing_folds = sum(r["getiri"] <= 0 for r in results)
    if losing_folds > 1 and median_return <= 0:
        return (f"zararli pencere sayisi fazla ({losing_folds}/3); "
                "medyan getiri sifir veya negatif")
    if losing_folds > 1:
        return f"zararli pencere sayisi fazla ({losing_folds}/3)"
    if median_return <= 0:
        return "medyan getiri sifir veya negatif"
    score = median_return - 0.5 * max(r["en_buyuk_dusus_%"] for r in results) - 1.5 * losing_folds
    if score <= 0:
        return f"risk-duzeltilmis puan sifir/negatif ({score:+.2f})"
    return "KABUL"


def _robust_score(results):
    """Reward repeatable returns; penalize drawdown and losing validation windows."""
    if _rejection_reason(results) != "KABUL":
        return float("-inf")
    returns = sorted(r["getiri"] for r in results)
    median_return = returns[len(returns) // 2]
    worst_drawdown = max(r["en_buyuk_dusus_%"] for r in results)
    losing_folds = sum(r["getiri"] <= 0 for r in results)
    score = median_return - 0.5 * worst_drawdown - 1.5 * losing_folds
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


def choose(data):
    """Choose by walk-forward robustness, never by the final holdout."""
    scores = {}
    LAST_DIAGNOSTICS.clear()
    for name in strategy.NAMES:
        for seconds in TIMEFRAMES:
            for atr_stop, reward_ratio in RISK_REWARD_GRID:
                folds = validate_candidate(data, name, seconds,
                                           atr_stop=atr_stop,
                                           reward_ratio=reward_ratio)
                key = (name, seconds, atr_stop, reward_ratio)
                LAST_DIAGNOSTICS[key] = folds
                scores[key] = _robust_score(folds)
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

    # Entry quality is measured only from information available at entry time.
    quality_by_symbol = {}
    score_bands = {
        "<0.5": {"count": 0, "wins": 0, "pnl": 0.0},
        "0.5-1.0": {"count": 0, "wins": 0, "pnl": 0.0},
        "1.0-1.5": {"count": 0, "wins": 0, "pnl": 0.0},
        "1.5+": {"count": 0, "wins": 0, "pnl": 0.0},
    }
    for trade in trades:
        meta = trade.get("entry_metadata") or {}
        if not meta:
            continue
        symbol = trade.get("symbol", "?")
        item = quality_by_symbol.setdefault(symbol, {
            "count": 0, "wins": 0, "pnl": 0.0, "score": 0.0,
            "rsi": 0.0, "atr_fraction": 0.0, "ema200_gap_pct": 0.0,
            "votes": 0, "rsi_count": 0, "ema_count": 0,
        })
        item["count"] += 1
        item["wins"] += trade.get("pnl", 0.0) > 0
        item["pnl"] += trade.get("pnl", 0.0)
        item["score"] += float(meta.get("signal_score") or 0.0)
        item["atr_fraction"] += float(meta.get("atr_fraction") or 0.0)
        item["votes"] += int(meta.get("sniper_votes") or 0)
        if meta.get("rsi") is not None:
            item["rsi"] += float(meta["rsi"])
            item["rsi_count"] += 1
        if meta.get("ema200_gap_pct") is not None:
            item["ema200_gap_pct"] += float(meta["ema200_gap_pct"])
            item["ema_count"] += 1
        score = float(meta.get("signal_score") or 0.0)
        band = "<0.5" if score < 0.5 else "0.5-1.0" if score < 1.0 else "1.0-1.5" if score < 1.5 else "1.5+"
        bucket = score_bands[band]
        bucket["count"] += 1
        bucket["wins"] += trade.get("pnl", 0.0) > 0
        bucket["pnl"] += trade.get("pnl", 0.0)

    if quality_by_symbol:
        lines.append("GIRIS KALITESI - sembol bazinda (yalnizca giris anindaki veri):")
        for symbol, item in sorted(quality_by_symbol.items(), key=lambda pair: pair[1]["pnl"]):
            count = item["count"]
            rsi_avg = item["rsi"] / item["rsi_count"] if item["rsi_count"] else 0.0
            ema_avg = item["ema200_gap_pct"] / item["ema_count"] if item["ema_count"] else 0.0
            lines.append(
                f"  {symbol}: skor ort {item['score']/count:.2f} | RSI ort {rsi_avg:.1f} | "
                f"ATR/fiyat ort %{100*item['atr_fraction']/count:.2f} | "
                f"EMA200 farki ort %{ema_avg:.2f} | Sniper oy ort {item['votes']/count:.1f} | "
                f"{item['wins']}/{count} kazanan | {item['pnl']:+.2f} USD"
            )
        lines.append("Sinyal skoru bandina gore sonuc:")
        for band, item in score_bands.items():
            if item["count"]:
                win_rate = 100 * item["wins"] / item["count"]
                lines.append(
                    f"  {band}: {item['wins']}/{item['count']} kazanan (%{win_rate:.1f}) | "
                    f"{item['pnl']:+.2f} USD"
                )
    else:
        lines.append("GIRIS KALITESI: Bu rapordaki eski islemlerde giris metaverisi yok.")
    # Keep every closed trade auditable: aggregate averages can hide mixed winners/losers.
    detailed = [trade for trade in trades if trade.get("entry_metadata")]
    if detailed:
        lines.append("ISLEM BAZINDA GIRIS KALITESI (kapanis zamani sirasiyla):")
        for trade in sorted(detailed, key=lambda item: (item.get("opened", 0), item.get("closed", 0))):
            meta = trade.get("entry_metadata") or {}
            rsi_value = meta.get("rsi")
            ema_value = meta.get("ema200_gap_pct")
            lines.append(
                f"  {trade.get('symbol', '?')} | acilis {trade.get('opened', '?')} | "
                f"RSI {float(rsi_value):.1f}" if rsi_value is not None else
                f"  {trade.get('symbol', '?')} | acilis {trade.get('opened', '?')} | RSI n/a"
            )
            lines.append(
                f"    skor {float(meta.get('signal_score') or 0.0):.2f} | "
                f"EMA200 farki {float(ema_value):+.2f}%" if ema_value is not None else
                f"    skor {float(meta.get('signal_score') or 0.0):.2f} | EMA200 farki n/a"
            )
            lines.append(
                f"    ATR/fiyat %{100 * float(meta.get('atr_fraction') or 0.0):.2f} | "
                f"Sniper {int(meta.get('sniper_votes') or 0)} oy | "
                f"{trade.get('reason', '?')} | {trade.get('pnl', 0.0):+.2f} USD"
            )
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


def _entry_funnel_summary(folds):
    """Aggregate entry-gate counters across the same validation folds."""
    keys = ("buy_signals", "already_open", "cooldown", "portfolio_risk",
            "discipline_or_critic", "sniper_rejected", "opportunity_rejected",
            "capital_rejected", "broker_buy_failed", "filled")
    totals = {key: 0 for key in keys}
    patterns = {}
    reason_groups = {
        "disiplin/critic": {},
        "sniper": {},
        "forvet": {},
        "defans": {},
    }
    reason_keys = {
        "disiplin/critic": "discipline_reasons",
        "sniper": "sniper_reasons",
        "forvet": "opportunity_reasons",
        "defans": "capital_reasons",
    }
    for fold in folds:
        funnel = fold.get("giris_funnel", {})
        for key in keys:
            totals[key] += int(funnel.get(key, 0))
        for pattern, count in funnel.get("sniper_vote_patterns", {}).items():
            patterns[pattern] = patterns.get(pattern, 0) + int(count)
        for label, key in reason_keys.items():
            for reason, count in funnel.get(key, {}).items():
                reason_groups[label][reason] = reason_groups[label].get(reason, 0) + int(count)
    stages = (
        f"BUY sinyali {totals['buy_signals']}",
        f"acik pozisyon {totals['already_open']}",
        f"cooldown {totals['cooldown']}",
        f"portfoy risk kilidi {totals['portfolio_risk']}",
        f"disiplin/critic {totals['discipline_or_critic']}",
        f"sniper ret {totals['sniper_rejected']}",
        f"forvet ret {totals['opportunity_rejected']}",
        f"defans ret {totals['capital_rejected']}",
        f"broker alim hatasi {totals['broker_buy_failed']}",
        f"gerceklesen alim {totals['filled']}",
    )
    vote_text = ", ".join(f"{name or 'oy yok'}:{count}"
                          for name, count in sorted(patterns.items())) or "oy dagilimi yok"
    reason_text = " ; ".join(
        label + ": " + ", ".join(f"{reason} ({count})"
                                 for reason, count in sorted(items.items(), key=lambda pair: -pair[1]))
        for label, items in reason_groups.items() if items
    ) or "ret nedeni kaydedilmedi"
    return " | ".join(stages) + " | sniper oy desenleri: " + vote_text + " | ret nedenleri: " + reason_text


def report(data):
    if not data:
        return "SONUC: veri yok, degerlendirme yapilamadi."
    (name, seconds, atr_stop, reward_ratio), scores = choose(data)
    lines = ["", "EGITIM bolumu: 3 kronolojik dogrulama penceresi",
             "Adaylar: strateji + zaman dilimi + ATR stop + risk/getiri hedefi"]
    for (n, t, stop, target), value in sorted(scores.items(), key=lambda x: -x[1]):
        shown = f"{value:+.2f}" if math.isfinite(value) else "elenmis"
        folds = LAST_DIAGNOSTICS.get((n, t, stop, target), [])
        reason = _rejection_reason(folds)
        fold_summary = " | ".join(
            f"P{i}: {fold['getiri']:+.2f}% / {fold['islem']} islem / DD %{fold['en_buyuk_dusus_%']:.2f}"
            for i, fold in enumerate(folds, 1)
        ) or "pencere verisi yok"
        lines.append(
            f"  {n:9} {t // 3600}s stop {stop:.1f} ATR hedef {target:.1f}R "
            f"puan: {shown} | {reason} | {fold_summary}"
        )
        if folds:
            lines.append("    GIRIS ELEME HUNISI: " + _entry_funnel_summary(folds))
    if not math.isfinite(scores[name, seconds, atr_stop, reward_ratio]):
        return "\n".join(lines + ["", "Dogrulanan veri sembolleri: " + ", ".join(sorted(data)), "SONUC: GUVENILIR ADAY YOK. Gercek parayla kullanmayin."])

    folds = validate_candidate(data, name, seconds,
                               atr_stop=atr_stop, reward_ratio=reward_ratio)
    lines += ["", f"SECILEN: {name} {seconds // 3600} saat | stop {atr_stop:.1f} ATR | hedef {reward_ratio:.1f}R",
              "Dogrulama pencereleri (her biri ayri 1.000 USD sanal portfoy):"]
    for i, fold in enumerate(folds, 1):
        lines.append(f"  Pencere {i}: {fold['getiri']:+.2f}% | dusus {fold['en_buyuk_dusus_%']:.2f}% | islem {fold['islem']}")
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
