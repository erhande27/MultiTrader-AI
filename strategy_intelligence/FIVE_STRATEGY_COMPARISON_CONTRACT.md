# Five-Strategy Comparison Contract

Status: research specification; comparison is **BLOCKED** until the rule cards and authorized market data below are complete. This file deliberately does not turn missing creator rules into invented rules.

## Objective

Compare the five candidate hypotheses in one reproducible research harness. No candidate may be ranked as best or described as profitable until every candidate has been tested on identical instrument/timeframe/date windows, execution-cost observations, position-sizing rules, and chronological out-of-sample folds.

Candidates:
1. Varis — liquidity sweep + CHoCH.
2. FXRebates — VWAP + ADX.
3. Little Panda — previous daily range.
4. QuantPad — MACD (12, 26, 9) + 200 EMA; reported stop uses a five-candle pullback; reported target is 1.5R.
5. EMA baseline — EMA 20/50 crossover; stop at the last swing; target 2R; a two-most-recent-signals acceptance rule was described but is not yet unambiguous.

## Frozen execution invariants

These are mandatory for every strategy and every fold:

- Indicators and signals may use only information available at or before the signal candle close.
- A signal confirmed at candle close can enter no earlier than the next candle open.
- No future candles, future cost observations, or revised future data may affect a past signal or fill.
- If stop and target are both touched in one OHLC candle, record the stop first.
- If a stop is crossed by an adverse opening gap, use the worse available opening price rather than the ideal stop price.
- One position at a time per strategy/instrument unless a later, explicit common portfolio specification supersedes this.
- Same initial equity, risk fraction, sizing method, contract multiplier, currency conversion, quantity step/minimum, fee, spread, slippage, market impact, and financing/funding/carry event series for every candidate on the same instrument.
- Use timestamped, authorized, historical two-sided execution costs. A fallback cost model may be used for diagnostics only and must force the result to manual review; it cannot qualify a strategy for ranking.
- Freeze parameters before chronological out-of-sample evaluation. Do not optimize on holdout folds.
- Report closed-trade count, net P/L, win rate, profit factor, expectancy in R, maximum mark-to-market drawdown, exposure/time-in-market, cost share, fold-by-fold results, and data/cost coverage.
- Keep instruments separate. BTC and gold results must not be pooled into one performance number.

## Candidate rule cards and unresolved definitions

### 1. Varis — liquidity sweep + CHoCH
Known from the research notes: liquidity sweep followed by change of character (CHoCH).
Required before implementation:
- Which liquidity pool is eligible: prior swing high/low, equal highs/lows, session high/low, previous day high/low, or a specified combination?
- Exact swing/pivot confirmation rule and lookback.
- What qualifies as a sweep (wick penetration, close back inside, minimum tick/ATR distance)?
- Exact CHoCH definition, structure pivot, confirmation close, and permitted entry order.
- Stop placement and target/R rule.
Current status: `RULES_INCOMPLETE`.

### 2. FXRebates — VWAP + ADX
Known from the research notes: VWAP and ADX are combined as a filter/setup.
Required before implementation:
- VWAP anchor and reset: session, daily, weekly, or event anchored; session timezone.
- VWAP entry relationship (cross, reclaim, rejection, or price-side filter).
- ADX period, threshold, and whether rising/falling ADX is required.
- Directional confirmation (e.g. DI+/DI−) if any.
- Stop, target, and exact entry timing.
Current status: `RULES_INCOMPLETE`.

### 3. Little Panda — previous daily range
Known from the research notes: previous daily range is used.
Required before implementation:
- Definition of “day” and timezone (UTC, exchange session, or broker server).
- Whether entries are breakouts, fades, retests, or another setup.
- Wick-touch versus candle-close confirmation and any buffer.
- Eligible trading session and maximum trades per day.
- Stop and target rules.
Current status: `RULES_INCOMPLETE`.

### 4. QuantPad — MACD + 200 EMA
Known from the research notes: MACD (12, 26, 9) with a 200 EMA filter; stop references a five-candle pullback; target is 1.5R.
Required before implementation:
- Exact MACD trigger (line/signal cross, histogram zero-cross, histogram slope, or another condition).
- Whether long/short direction is gated by close relative to 200 EMA, EMA slope, or both.
- Exact five-candle pullback definition and stop anchor (lowest low/highest high of five completed candles, or another rule).
- Entry confirmation and handling of a gap beyond the trigger.
Current status: `PARTIALLY_SPECIFIED`; the missing entry/confirmation rule prevents faithful testing.

### 5. EMA baseline — EMA 20/50
Known from the research notes: EMA 20/50 crossover, last-swing stop, 2R target. A rule was also described in which the two most recent signals are checked and a new signal is accepted if both achieved target, otherwise skipped.
Required before implementation:
- Does the two-signal check refer to the two prior completed trades, the two prior raw crossover signals, or two signals in a separate validation window?
- What constitutes “achieved target” for a signal that has not yet entered, or remains open at the end of the evaluation window?
- Are the two outcomes evaluated sequentially before each new signal, and does the rule reset after a skipped signal?
- Exact swing definition/lookback and whether the swing must be confirmed before signal close.
Current status: `PARTIALLY_SPECIFIED`; the two-signal filter and swing rule need precise semantics.

## Data and authorization gates

A comparison is not eligible unless all are true for the selected instrument/timeframe:
- OHLCV source, instrument identifier, timezone, bar interval, adjustment/roll policy, and coverage dates are recorded.
- Bars are chronological, unique, complete or have explicitly reported gaps, and pass OHLC validation.
- Historical two-sided spread, commission, slippage, and market-impact observations are authorized, timestamped, and cover every entry and exit fill without looking forward.
- Applicable funding, rollover, dividends, futures rolls, financing, borrow, and contract specifications are included where relevant.
- The sample includes a declared development period and untouched chronological validation period, with sufficient bars and trades per fold.
- Provider terms/permission and retention constraints are documented. A public endpoint is not, by itself, evidence of permission for automated collection or commercial/research reuse.

Known current blockers recorded in PR #79:
- BiQuote XAUUSD H4 history was limited to 180 closed candles in the observed API window, below the 220-bar warmup and 280-bar three-fold target. This must be rechecked from the provider before any future run.
- Kraken public OHLC was limited to 720 committed candles and is not currently approved/eligible as historical execution-cost evidence for this comparison.
- No complete, authorized, matching historical execution-cost dataset has been established for all five candidate strategies.
- TikTok global live-stream discovery is inactive; no exhaustive global TikTok corpus has been ingested. User-supplied notes/transcripts and explicitly authorized routes must remain distinguishable.

## Required stage gates

1. **Rule freeze:** each candidate has a complete, source-linked, human-reviewed rule card; unresolved fields are not silently defaulted.
2. **Data freeze:** same eligible instrument/timeframe/date window and validated bars for all candidates.
3. **Cost freeze:** identical, timestamp-covered, authorized execution-cost and carrying-cost assumptions.
4. **Engine parity:** same sizing, risk, fills, gap handling, stop priority, and portfolio constraints.
5. **Unit/regression tests:** causal indicators, next-open entries, same-bar stop priority, gap fills, timestamp alignment, no look-ahead, and reproducible results.
6. **Walk-forward:** fixed parameters, non-overlapping chronological OOS folds, no tuning on OOS.
7. **Independent audit:** repeat the frozen run from the manifest and compare checksums/metrics.
8. **Decision report:** rank only candidates passing all evidence gates. If none pass, report “no reliable candidate”; do not force a winner.

## Current decision

**NO STRATEGY SELECTED. NO FAIR FIVE-WAY BACKTEST CLAIMED. NO LIVE OR REAL-MONEY TRADING.**

The current repository contains generic EMA trend, RSI mean-reversion, momentum, order-flow, scalping and breakout prototypes. It does not yet faithfully implement these five creator-specific hypotheses. PR #80 adds execution-timing/look-ahead regression tests; it does not complete the candidate engines.

This contract is a readiness artifact, not a backtest result or a claim that the missing rules/data have been acquired.
