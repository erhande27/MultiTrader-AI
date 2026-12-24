# Global Trade Strategy Intelligence (GTSI)

A research-only module for discovering trading methods described in public, lawfully accessible content and testing explicit hypotheses against independent OHLCV data.

## Scope
- Markets: gold, FX, crypto, equities, futures.
- Inputs: manually supplied notes/transcripts, permitted exports, and authorized source adapters. No private-account access, credential harvesting, or TikTok scraping/bypass.
- Extraction: market, instruments, timeframe, direction, indicators, entry/exit/stop/target clues, source provenance and confidence.
- Validation: transparent OHLCV breakout prototype with fees/slippage, out-of-sample split, drawdown, profit factor, expectancy and trade count.
- No broker integration, no real orders, no profit guarantees.

## Run
Python 3.10+
```bash
cd strategy_intelligence
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8010
```
Open `/docs` for API documentation.

## API
- `GET /` or `GET /dashboard` — responsive research dashboard for source entry and strategy review.
- `GET /health`
- `POST /sources/ingest` — submit a public-content transcript/notes.
- `GET /strategies` — list extracted strategy hypotheses.
- `POST /backtests/breakout` — test a defined breakout hypothesis on supplied OHLCV bars.
- `GET /reports/summary` — aggregate research counts.
- `GET /reports/ranking` — rank stored backtests by conservative evidence status and out-of-sample metrics.

## Ingestion example
```json
{"platform":"tiktok","url":"https://www.tiktok.com/@creator/video/123","title":"Gold H4 breakout","language":"en","market":"gold","text":"I trade XAUUSD on the 4 hour chart. Buy on a 20 candle high breakout, ATR stop, 2R target. RSI filter."}
```
The URL is provenance only; the service does not fetch it.

## Backtest payload
Supply chronological bars: `timestamp, open, high, low, close, volume`. The prototype supports long, short, or two-sided breakout research. It enters on next-bar open after a prior-window high/low breakout, uses an ATR stop and fixed R target, charges fees and slippage, and reports separate in-sample / out-of-sample metrics. When a complete market context is supplied it sizes positions using contract multipliers, quote-to-account conversion, and venue quantity increments. It still does not model margin, liquidation, funding cashflows, borrow, partial fills, market impact, survivorship bias, or complete corporate-action processing.

## Research integrity rules
1. A creator's claim is an unverified claim until independently tested.
2. Preserve source URL, capture date, extraction confidence and raw text hash.
3. Do not infer profitability from likes, views, win-rate claims or screenshots.
4. Freeze parameters before out-of-sample evaluation; do not repeatedly tune on the holdout.
5. Use adequate sample sizes and multiple regimes before promoting a candidate.
6. This software is research tooling, not investment advice or an execution system.


## Global discovery API (v0.2)
- `GET /discovery/catalog` returns the five-market query seed catalogue, language set, and allowed source classes.
- `GET /discovery/catalog?markets=gold,forex` limits the catalogue to selected markets.
- `POST /sources/ingest/batch` accepts 1–100 source records in one JSON array. Exact duplicate transcript text is counted and skipped; individual failures are returned without hiding successful imports.
- `POST /sources/ingest` remains available for one record.

The catalogue includes multilingual search phrases for gold, FX, crypto, equities, and futures. It does not itself query TikTok or other platforms. Production collection must use approved platform APIs, licensed data providers, or user-supplied exports. TikTok's public research access is eligibility-gated and is not a general commercial firehose; complete global live-stream coverage must not be claimed.

## Example batch payload
```json
[
  {
    "platform": "user_supplied",
    "url": "https://www.tiktok.com/@creator/video/123",
    "title": "Gold H4 breakout notes",
    "language": "en",
    "market": "gold",
    "text": "I trade XAUUSD on 4h. Buy a 20 candle high breakout, ATR stop and 2R target."
  }
]
```

## Current maturity
This is an early research prototype. Extraction uses transparent keyword heuristics; it is not yet multilingual semantic understanding. Separate prototype engines are available for breakout, trend-following, mean-reversion, and momentum; scalping and order-flow still require higher-resolution market data. No TikTok live-stream crawler or automatic video transcription is included.


## Authorized source adapter framework (v0.3)
The provider-neutral adapter contract lives in `app/sources.py`. An adapter must explicitly declare `authorized = True`, provide an `authorization_reference` (provider terms or approval record), expose a stable name, and return normalized `SourceIn` records. Collection is bounded to 1–100 records per cycle; the registry rejects unapproved adapters and duplicate names. The collector reports successes, duplicates, and per-record failures separately.

No provider credentials or platform-specific connector is bundled. A production connector must be built only after the relevant platform/API terms, account eligibility, quotas, attribution, and data-retention requirements are confirmed. The framework intentionally has no generic URL fetcher, login automation, TikTok scraper, or access-control bypass.


## Data quality and validation notes (v0.4)
- OHLCV bars must contain valid ISO-8601 timestamps, strictly increasing with no duplicates, finite positive OHLC prices, and internally consistent high/low bounds.
- In-sample and out-of-sample trade metrics are returned separately and passed to the evidence gate. Open end-of-data positions are marked to market but excluded from closed-trade win-rate and profit-factor calculations.
- The dashboard is served at `/dashboard`; it displays research counts, recent extracted hypotheses, and a form for adding user-provided transcripts.
- The breakout and other OHLC research engines support long, short, or two-sided modes. Contract-aware sizing is applied when complete multiplier/conversion/quantity-step context is supplied. This is not yet a five-market institutional-grade simulator: margin, futures expiry mechanics, FX rollover, crypto funding, full corporate actions, order-book depth, and partial fills remain unmodeled.


### Direction control
The `POST /backtests/breakout` request accepts `direction: "long"`, `"short"`, or `"both"` (default: `"long"`). Two-sided mode holds at most one position at a time and selects the first qualifying signal in the configured order. Short-side simulation is still a simplified research model and must not be treated as a live execution specification.


## Scheduled Telegram research reports
Daily Telegram summaries are opt-in and disabled by default. When the app starts, the scheduler is created only if all three settings are present:
- `GTSI_TELEGRAM_ENABLED=true`
- `GTSI_TELEGRAM_BOT_TOKEN=[your bot token]`
- `GTSI_TELEGRAM_CHAT_ID=[destination chat id]`

Optional schedule settings:
- `GTSI_REPORT_TIMEZONE=Europe/Istanbul`
- `GTSI_REPORT_HOUR=9`
- `GTSI_REPORT_MINUTE=0`

Keep the bot token in the host's secret environment configuration; never commit it to GitHub or paste it into source files. The report contains aggregate research counts and the top three backtest evidence rows only. It does not send orders or trade signals. No report is sent until the enable flag and both credentials are configured. Automated source collection is not activated because no provider API/authorization credentials have been configured yet.


## Market-specific validation readiness
`GET /validation/profiles` lists data conventions for gold, forex, crypto, equities, and futures. Backtest requests may include a `market_context` object. The response returns `market_data_validation.ready`, missing fields, and known risks. Examples:
- Gold futures: instrument type, quote currency, tick size, contract multiplier, roll method.
- Forex: base/quote currencies, pip size, lot size.
- Crypto perpetuals: venue, market type, quote currency, funding series, contract multiplier.
- Equities: exchange, split-adjustment status, dividend policy.
- Futures: exchange, multiplier, tick size, roll method.

A missing field does not fabricate a value; it marks the market context as incomplete. These are readiness checks, not full market-specific simulation engines.


### TikTok access eligibility
The official TikTok Research API is not a general commercial data feed. TikTok states that creators, advertisers, and commercial users are not eligible for Research Tools; applicants must meet eligibility criteria and receive project approval. Therefore this commercial-oriented prototype does not automatically connect to Research API. It accepts lawful user-provided TikTok transcripts/exports and can host a future connector only if an authorized access route is confirmed.


## Strategy family classification
Extracted hypotheses are tagged with available family clues such as breakout, trend-following, mean-reversion, momentum, scalping, and order-flow. The API stores these tags and exposes `backtest_support`. At present only the breakout prototype is executable in the research backtester; other families are explicitly marked `not_yet_supported` rather than being run through an unrelated model.


## Android Termux
The requirements avoid Uvicorn's optional native extras for better portability on Termux:
```bash
pkg update -y && pkg install python git -y
git clone https://github.com/erhande27/MultiTrader-AI.git
cd MultiTrader-AI
git fetch origin feature/global-trade-strategy-intelligence
git checkout feature/global-trade-strategy-intelligence
cd strategy_intelligence
python -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8010
```
Open `http://127.0.0.1:8010/dashboard` on the same device. Keep the service bound to localhost unless a protected access layer is configured; do not expose the unauthenticated research dashboard directly to the public internet.


## Official YouTube metadata discovery (v0.5)
The optional `POST /sources/collect/youtube` endpoint uses the official YouTube Data API v3 `search.list` endpoint to discover public videos by market and search terms. It stores the video's public title, description, URL, and available language metadata as a research lead. **It does not download or transcribe video audio**, and extracted strategy clues from descriptions remain unverified.

Configure the API key only in the server's environment:
```bash
export GTSI_YOUTUBE_API_KEY="YOUR_OWN_YOUTUBE_DATA_API_KEY"
```

Example request:
```json
{
  "market": "gold",
  "terms": ["XAUUSD gold trading strategy", "gold H4 breakout"],
  "languages": ["en"],
  "limit": 10
}
```

The endpoint returns `503` when no API key is configured. It is bounded to 1–25 videos and up to five search phrases per request. Review YouTube API Services Terms and Developer Policies, quotas, and attribution requirements before enabling it. Never commit the API key to GitHub. This adapter is a public-video discovery source, not a TikTok connector and not a complete global market-content feed.

References:
- YouTube Data API `search.list`: https://developers.google.com/youtube/v3/docs/search/list
- YouTube API Services Terms: https://www.youtube.com/t/terms


### Scheduled YouTube discovery
Daily public-video metadata discovery is also opt-in:
- `GTSI_YOUTUBE_COLLECTION_ENABLED=true`
- `GTSI_YOUTUBE_API_KEY=[your API key]`
- `GTSI_YOUTUBE_MARKETS=gold,forex,crypto,equities,futures` (optional; defaults to all five)
- `GTSI_YOUTUBE_COLLECTION_LIMIT=5` (1–25 per market)
- `GTSI_YOUTUBE_LANGUAGES=en,tr`
- `GTSI_YOUTUBE_COLLECTION_HOUR=7`
- `GTSI_YOUTUBE_COLLECTION_MINUTE=0`
- `GTSI_REPORT_TIMEZONE=Europe/Istanbul`

The collector runs up to three profit-result search phrases per configured market per daily run, stores collection history, and records unrelated/non-profit results as skipped. Exact duplicate source fingerprints are also skipped. Check `GET /reports/collections`. A manual one-off run is available at `POST /sources/collect/youtube/daily`, but it still requires the explicit enable flag and API key. This can consume YouTube Data API quota; the default is disabled. The collector stores public metadata only, not video transcripts.


## Additional strategy-family research engines (v0.6)
`POST /backtests/strategy` currently accepts three separate prototype families:
- `trend_following`: EMA fast/slow crossover; signals are evaluated on candle close and entered at the next candle open.
- `mean_reversion`: RSI oversold/overbought entries with a 50-line signal exit; signals are evaluated on candle close and entered at the next candle open.\n- `momentum`: rate-of-change threshold entries with zero-line exits; signals are evaluated on candle close and entered at the next candle open.

Both use ATR stops, fixed R targets, configured fees/slippage, conservative same-candle stop priority, and separate in-sample/out-of-sample metrics. Adverse opening gaps are filled at the open; target gaps are filled conservatively at target. The engines are distinct from the breakout prototype and remain simplified OHLC research models. They do not yet model full market microstructure, order-book liquidity, partial fills, or all instrument-specific contract mechanics.


## Contract-aware position sizing (v0.7)
When `market_context` includes a positive `contract_multiplier`, `quote_to_account_rate`, `quantity_step`, and `minimum_quantity`, the backtest calculates order quantity from the configured cash risk, stop distance, contract value, and account-currency conversion. Quantity is rounded down to the venue increment. If the resulting quantity is below the venue minimum, the simulated entry is skipped rather than inventing a fractional contract.

If these sizing inputs are missing, the prototype falls back to normalized risk units for exploratory analysis only. Market readiness remains false and the candidate is downgraded to manual review. A complete context must include each market profile's fields, including split-adjusted equity data, futures roll method, FX lot/pip conventions, or crypto perpetual funding series where applicable.

This still does not model margin, liquidation, borrow, funding cashflows, dividends, corporate actions beyond the split-adjustment declaration, partial fills, order-book depth, or all venue-specific fees. The market-context check is not a substitute for a full exchange/broker simulator.


### EMA micro-trend scalping prototype
The strategy endpoint also accepts `strategy_family: "scalping"` only on 1m, 3m, 5m, or 15m bars. It uses EMA crossover entries, ATR/R exits, and a configurable maximum holding period (`scalp_max_holding_bars`). This is one narrowly defined EMA scalp prototype, not a claim to support every scalping method. Results are especially sensitive to spread, latency, and execution costs; configure conservative fee/slippage inputs and do not treat OHLC-only fills as live-fill estimates.


### Aggressor-volume order-flow prototype
`POST /backtests/strategy` accepts `strategy_family: "order_flow"` with one `order_flow_bars` record for each OHLC bar. Each record must contain the exact matching timestamp plus nonnegative `buy_volume` and `sell_volume`. The engine calculates normalized volume imbalance, enters on a configured threshold, and exits when imbalance crosses zero; it uses the shared ATR/R exits and contract-aware sizing.

This is explicitly an aggregated aggressor-volume prototype. It is **not** a full order-book/footprint simulator: it does not model queue position, depth, cancellations, hidden liquidity, trade classification errors, or exchange event sequencing. Data providers must document how buy/sell aggressor volume is classified.


## Expanding-window rolling validation (v1.0)
`POST /validation/rolling` runs 2–5 chronological out-of-sample folds with fixed strategy parameters. Each fold expands the historical training window and evaluates a distinct, non-overlapping next segment. The response reports fold-level out-of-sample trades, expectancy, profit factor, and consistency, plus aggregated out-of-sample metrics. For order-flow strategies, aligned order-flow bars are sliced with OHLC bars.

This is a stability check, not parameter optimization: no parameters are selected or tuned inside the fold. It requires at least 60 initial-history bars plus 20 bars per fold. Open positions at the end of each fold are excluded from closed-trade statistics. The fold drawdown field is the full replay-window drawdown, not a pure OOS-only drawdown. A positive result still requires independent review and forward paper testing.


### Additional prototype families: scalping and order flow
The research API also exposes two experimental families through `POST /backtests/strategy` and `POST /validation/rolling`:
- `scalping`: EMA crossover prototype restricted by schema to 1m, 3m, 5m, or 15m candles, with a configurable maximum holding-bar limit. This is **not** tick-level scalping and cannot represent queue priority, spread changes, latency, or partial fills.
- `order_flow`: a signed buy/sell volume imbalance prototype. It requires one timestamp-aligned `order_flow_bars` record per OHLC bar, each with positive total buy+sell volume. These values must come from a legitimate aggressor-side trade classification feed; ordinary candle volume is not a substitute.

These families are experimental research implementations, not production-ready execution models. Every market result remains `manual_review` until the market's full lifecycle and venue-specific cost simulation is independently validated. A complete market context only confirms that key instrument fields were supplied; it does not set `simulation_complete=true`.


### Drawdown measurement
Breakout and strategy-family backtests now include open-position liquidation value in the equity peak-to-trough drawdown calculation at every candle close (`drawdown_method=bar_close_mark_to_market`). A trade signal is not marked before its next-bar entry. This is more conservative than realized-trade-only drawdown, but it still does not capture every intrabar excursion or tick-level liquidation path.


### Market-specific holding cashflows
When supplied in `market_context`, holding cashflows are included in backtest PnL, R-multiples, and mark-to-market drawdown:
- Crypto perpetuals: timestamped funding-rate events with mark prices. Positive funding is paid by longs and received by shorts.
- Equities: ex-date dividend cashflows when `dividend_policy=cashflow`; set `adjusted_total_return` when historical prices already embed dividend total return to avoid double counting.
- Forex: timestamped side-specific rollover cash per quantity unit.
- Futures: timestamped side-specific roll cash per quantity unit.
- Gold: optional timestamped side-specific financing cash per quantity unit.

All rates and cash amounts must come from the selected venue/data provider. The engine does not infer carry from OHLC candles. Invalid or missing event values are skipped with per-trade warnings; the market readiness validator requires non-empty event data when the selected context says those cashflows are required. These additions do not complete the broader venue simulation: `simulation_complete` remains false until spread, commission, market impact, margin, lifecycle and liquidity models are independently verified.


### Provider-sourced execution costs (v1.1)
Both backtest endpoints accept a `market_context.execution_costs` object with:
```json
{
  "spread_bps": 1.2,
  "commission_bps": 0.5,
  "slippage_bps": 0.8,
  "market_impact_bps": 0.2,
  "source": "broker or venue fee schedule identifier",
  "as_of": "2026-12-23T00:00:00Z"
}
```
The simulator applies half-spread plus commission, slippage, and provider-supplied market-impact estimate on each fill. Per-trade responses disclose the applied model, cost, source, and timestamp. The values must come from the relevant instrument/venue and historical period; the system does not invent them from OHLCV. If provenance is absent, the legacy request-level fee/slippage assumptions are used with a warning and the market readiness gate remains blocked.

This is a more explicit cost model, not proof of execution realism. The following still prevent `simulation_complete=true`: historical variable spread and fee schedules, volume participation/partial fills, order-book depth and queue position, margin and liquidation engine, short-borrow/locate rules, exchange expiry/settlement and roll fills, corporate-action completeness, and tick-level path reconstruction. These require licensed/provider data and venue rule specifications. Do not interpret any backtest as deployable or profitable while these gates remain open.


### Historical execution-cost observations (v1.2)
For time-varying costs, `market_context.execution_costs` may use a chronological observation schedule instead of root-level static basis-point fields:
```json
{
  "source": "licensed venue historical cost feed",
  "as_of": "2026-12-23T00:00:00Z",
  "max_age_seconds": 3600,
  "observations": [
    {
      "timestamp": "2026-12-23T09:00:00Z",
      "spread_bps": 1.2,
      "commission_bps": 0.5,
      "slippage_bps": 0.8,
      "market_impact_bps": 0.2
    }
  ]
}
```
Each fill selects the latest observation at or before its timestamp. Observations must be strictly chronological, have finite nonnegative values, and be within `max_age_seconds`; no future observation is used and stale/missing coverage falls back to legacy request-level costs with an explicit warning. Backtest metrics count the execution-cost models used and expose `provider_cost_coverage_complete` and `execution_cost_fallback_trades`. Any missing historical coverage forces `manual_review`.

The static snapshot form remains supported for smoke tests and coarse research, but it is not a substitute for historical time-of-day/session costs. The model still does not simulate order-book depth, volume participation, partial fills, queue priority, latency, margin calls, exchange liquidation, borrow/locate, or intrabar tick paths. `simulation_complete` therefore remains false for all five market families. A production-grade market simulator cannot be declared complete until venue-specific historical data and lifecycle rules are supplied and independently validated.


### Market-specific completion gates
`GET /validation/profiles` now lists separate evidence requirements for each market instead of one generic checklist:
- Gold: broker bid/ask history, financing or futures roll/settlement, tick/contract specs, margin and liquidation.
- Forex: pair/session spreads, per-lot costs, dated rollover calendar, pip conversion, leverage and stop-out rules.
- Crypto: venue contract/fee history, funding and mark/index data, order-book depth, partial fills, margin/liquidation and outages.
- Equities: point-in-time universe including delisted names, complete corporate actions, auctions/halts, borrow/locate and financing.
- Futures: individual contract history, expiry/settlement/notice dates, actual roll fills, tick value, margin changes and price limits.

The API reports these as open simulation gaps and deliberately keeps `simulation_complete=false`. This makes missing provider data explicit; it does not manufacture historical data or declare a market complete.


## API-key-free reference data (v0.7)

GET /reference-data/rate/{base}/{quote}?date=YYYY-MM-DD retrieves a dated or latest Frankfurter reference rate without an API key. Example: /reference-data/rate/EUR/USD?date=2026-12-23.

This source is suitable only for historical currency/reference conversion context. Frankfurter publishes reference/mid rates, not executable bid/ask quotes or OHLCV bars. It supplies no venue commission, spread history, slippage, market impact, financing, funding, borrow, liquidity, or fill data. The API response explicitly sets backtest_eligible=false and execution_cost_eligible=false; it must never make a market profile or simulation complete.

Current safe-source decision:
- Frankfurter: enabled for reference-rate context only; no key. Frankfurter states that underlying central-bank/provider terms apply to the rates; do not assume a blanket commercial-use licence.
- Binance public endpoints: not integrated by default. Although public market-data endpoints need no API key, Binance's current market-data terms restrict use in commercial financial products and commercial trading-bot platforms without a commercial licence. Reassess only with written licensing clearance.
- Stooq: not selected because unauthenticated download availability is not sufficiently dependable/clear for a production adapter.

No API-key-free provider has yet been approved here as a complete, commercial-use-cleared OHLCV plus historical execution-cost feed for gold, FX, crypto, equities, or futures. Unsupported market/timeframe combinations must remain unavailable or manual_review; do not synthesize candles, spreads, fees, or fill costs from reference rates.

Provider documentation:
- Frankfurter: https://frankfurter.dev/
- Binance market-data-only endpoint: https://developers.binance.me/en/docs/products/spot/faqs/market_data_only
- Binance market-data terms: https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/357e770240217327e18cb0709bffb5012253c00efaa7b52eb96add4d2fdb99c9.pdf


## Keyless Kraken spot OHLC (v0.8)

An opt-in read-only endpoint is available at `GET /market-data/kraken/ohlc?pair=BTC%2FUSD&interval=60`. It uses Kraken's public Spot REST OHLC endpoint and requires no API key. Supported intervals are 1, 5, 15, 30, 60, 240, 1440, 10080 and 21600 minutes. The adapter validates the payload, normalizes timestamps to UTC, preserves zero-trade intervals as explicit metadata, and removes Kraken's final still-forming candle before returning bars.

**Disabled by default.** Kraken's API guidance says prior permission is required for certain non-personal commercial uses of publicly accessible API data. Do not enable this adapter for a commercial product unless the applicable terms/permission have been confirmed. Only after that confirmation may the operator set `GTSI_KRAKEN_DATA_AUTHORIZED=true`. This flag is an operator assertion, not proof of permission.

**Coverage limits:** Kraken's REST OHLC endpoint returns at most 720 committed candles plus the current forming candle; older bars cannot be requested through this endpoint. It covers only Kraken-listed spot crypto pairs, not global crypto markets, perpetuals, FX, gold, equities, or futures. The endpoint supplies no historical executable bid/ask, fees, slippage, market impact, funding, order-book depth, margin or liquidation data. The adapter therefore sets `backtest_eligible=false` and `execution_cost_eligible=false`; it is a data preview/collection route only and is not wired as a completed backtest feed.

Official references:
- Kraken public market-data authentication: https://docs.kraken.com/exchange/guides/overview
- Kraken OHLC endpoint and 720-candle limit: https://docs.kraken.com/api-reference/market-data/get-ohlc-data
- Kraken API terms / prior permission note for non-personal commercial data use: https://docs-legacy.kraken.com/api/docs/guides/global-intro/
- Kraken downloadable full OHLCVT history (coverage and caveats): https://support.kraken.com/in/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-volume-trades-data


## Gold historical data audit (2026-12-24)

The repository currently contains `data/biquote_xauusd_h4.json`, a local XAUUSD H4 midpoint archive with 391 completed candles as of 2026-12-23: 193 candles attributed to the Dukascopy bid/ask midpoint process and 198 attributed to BiQuote. This is a mixed-source research archive, not an exchange-licensed gold benchmark or a guaranteed executable broker feed.

**The 391-candle count does not clear the gold data gate.** Dukascopy's published website terms limit use to personal, non-commercial purposes and restrict automated collection without prior written consent. BiQuote's terms permit certain commercial in-product use only to the extent it can grant those rights, and expressly say underlying third-party source terms may also apply. No written clearance covering the complete mixed archive and its full source lineage is recorded in this repository.

Accordingly, the market-data catalogue records the archive for transparency but sets `backtest_eligible=false` and `execution_cost_eligible=false`. Do not use the mixed archive to claim a commercially cleared gold backtest, do not redistribute raw bars, and do not present midpoint candles as executable bid/ask prices. The 220-bar warm-up and 280-bar research thresholds are quantity checks only; they do not override source authorization or data-quality gates.

To reopen this gate, obtain written permission covering the intended automated retrieval, storage, research/backtesting and commercial product use for each underlying source, or replace the restricted portion with a source whose licence explicitly covers those uses. Then verify source continuity, session gaps, timestamps, bid/ask reconstruction, and venue-specific execution costs before running any strategy evaluation.

Provider terms and documentation:
- Dukascopy website terms: https://www.dukascopy.com/swiss/english/legal-pages/terms-of-use/
- Dukascopy historical export: https://www.dukascopy.com/swiss/english/marketwatch/historical/
- BiQuote terms: https://api.biquote.io/terms.html
- BiQuote OHLC documentation: https://biquote.io/docs/


## No-key provider coverage endpoint

`GET /market-data/catalog` reports the actual integrated no-key source coverage for all five market families. Current state: Frankfurter supplies reference rates only (not forex OHLCV); Kraken supplies opt-in Kraken spot OHLC only (not historical execution costs); gold, equities and futures have no integrated no-key OHLCV source in this module. The endpoint explicitly reports `global_simulation_complete=false`. This catalogue is the source-of-truth for the current connector coverage and does not infer coverage from generic asset availability.


## Broker-specific FX bid/ask and rollover data (v0.9)

The FX pipeline now has a strict normalizer for OANDA v20 historical candles requested with both bid and ask components (price=BA). Forex execution-cost schedules also require explicit broker authorization evidence; a source label alone is not permission. It accepts only complete, strictly chronological candles with finite, valid OHLC values and a non-inverted bid/ask open and close. The adapter requires an explicit source-authorization record and deliberately reports backtest_eligible=false and execution_cost_eligible=false: bid/ask candles alone do not provide historical commission, slippage, market impact, or rollover cashflows, and the adapter is not connected to an account or network request.

FX rollover events are accepted only when they are dated, chronological, denominated in the instrument quote currency, carry side-specific cash_per_unit_long and cash_per_unit_short amounts, include days_charged, and include broker/source plus written-authorization evidence. Multi-day rollover amounts must already include the full amount charged for those days; the engine does not multiply rates or invent triple-swap values. Missing or unauthorized rollover events are skipped with an explicit warning and fail the FX readiness check when rollover_required=true.

OANDA is a technically suitable candidate for personal/internal research: its v20 API supports historical bid/ask candles and instrument financing-day metadata. However, its API licence limits use to the licensee's internal use and prohibits providing OANDA rates to third parties without written permission. Therefore no OANDA account token is configured, no data is fetched by this module, and no commercial or third-party use is assumed. Written provider permission and a user-owned v20 account/token would be needed before a live read-only connector is enabled.

Official references:
- OANDA v20 API introduction: https://developer.oanda.com/rest-live-v20/introduction/
- OANDA historical bid/ask candle guide: https://help.oanda.com/us/en/faqs/api-user-guide.htm
- OANDA instrument financing schema: https://developer.oanda.com/rest-live-v20/primitives-df/
- OANDA API licence (internal use / data restrictions): https://legal.oanda.com/?code=api_license_agreement_oap&language=en
- OANDA financing methodology and historical rates: https://www.oanda.com/us-en/trading/financing-fees/


## Crypto spot, perpetual and dated-futures separation (v1.0)

Crypto market context now distinguishes exactly three market types: spot, perpetual and dated_future. The Kraken public OHLC adapter is explicitly labelled venue=Kraken and market_type=spot; it cannot be treated as a perpetual or dated-futures feed. The catalogue reports spot as the only integrated crypto market type and marks perpetual and dated futures unsupported.

Perpetual funding cashflows now require venue/instrument identity, explicit source authorization, a funding interval, chronological funding events with both mark and index prices, and liquidation rules (margin mode, initial/maintenance margin, liquidation fee and maximum leverage). Missing or unauthorized evidence causes funding cashflows to be skipped and the market readiness gate to fail. Spot profiles reject derivative funding/liquidation fields. Dated futures require an expiry, settlement method and margin rules; continuous contracts additionally require roll events.

No perpetual or dated-futures price/funding feed is connected. Kraken Spot remains opt-in, capped-history, and not backtest- or execution-cost-eligible; no derivatives data is inferred from spot OHLC. This separation prevents a spot price history from being misrepresented as a perpetual/futures simulation.


## Equity corporate actions and delisted-universe controls (v1.1)

Equity research now requires a provider-authorized corporate-action record and explicit point-in-time coverage metadata. The normalizer validates split ratios, cash/stock dividends, mergers, spin-offs, symbol changes and delisting outcomes; it rejects unknown delisting outcomes rather than assigning a fabricated recovery value. Dividend cashflows require separate source-authorized, quote-currency cash-dividend events, and short positions owe the corresponding dividend amount.

An equity context is not ready unless the provider confirms complete corporate-action coverage, the split-adjustment method and reference are recorded, and the tested universe includes delisted securities. This module normalizes event metadata only; it does not yet apply split adjustments to historical OHLC/volume, reconstruct merger/spin-off holdings, or create a point-in-time survivorship-free universe. It therefore reports corporate-action normalization separately from backtest eligibility, and global simulation remains incomplete.


Equity readiness also requires a delisted-universe reference and an explicit as-of date; a bare boolean assertion is not enough. The corporate-action normalizer does not adjust OHLC or volume itself, so even a validated action feed is not yet a deployable or backtest-eligible equity data set.


## Futures expiry, margin and contract-roll controls (v1.2)

Futures readiness now requires an authorized exchange/broker contract specification with contract symbol, expiry, first-notice and last-trade dates, settlement method, tick size/value, multiplier and initial/maintenance margin. Continuous-contract research additionally requires a chronologically ordered contract chain and provider-authorized roll events with old/new contract identifiers, actual old/new fill prices, quote currency and a declared calendar/volume/open-interest/manual roll method. A roll after the old contract's last-trade date is rejected.

Roll transitions are not treated as generic cashflows: the engine no longer adds roll price differences as if they were cash credits/debits. Actual old/new contract fills and roll execution costs must be modeled explicitly. The normalizer validates metadata only and keeps backtest_eligible=false until historical contract-level prices, actual roll execution costs, margin history, liquidity and settlement behavior are integrated. No futures data provider is currently connected.


## Market-specific execution-cost and forward-validation gate (v1.3)

Execution-cost inputs must state cost_basis=per_fill_bps, all four non-negative components (full spread, commission, slippage and market impact), provider/source, as-of time and explicit source-authorization evidence. Historical observations must be strictly chronological, carry an explicit max_age_seconds, and not postdate the as-of time. A fill uses the latest observation at or before its timestamp; stale or missing coverage triggers the legacy fallback warning and is not validation-grade.

Market readiness now requires source authorization for execution costs across gold, forex, crypto, equities and futures. The simulator receives the market identity and refuses to treat an unauthorized cost snapshot as provider-sourced. Forward/rolling validation is stricter than a single exploratory run: every out-of-sample fill must use provider-sourced historical observations; a static cost snapshot does not count as historical coverage. Any missing/stale/fallback fill marks the evaluation manual_review. Per-contract futures commissions must be normalized into the declared per-fill-bps basis by a licensed source; the engine does not silently convert or invent them.


Static cost snapshots are usable only for fills at or after their as-of timestamp and within the declared max_age_seconds; they cannot be projected backward into earlier historical bars. Historical observation schedules must end no later than as_of. These chronology checks prevent future cost information from leaking into earlier backtest fills.


## Trading-result video triage and minimal retention (v1.4)

Every submitted source is classified into a compact evidence record: profit claim, loss claim, mixed result, strategy explanation, other trading content, or unrelated content. The classifier separately records numeric claims, strategy-detail clues and promotional red flags. These are creator claims only; the API always reports `verified_profit=false` and requires independent market-data testing.

- `GET /sources/evidence` lists compact source evidence; filter with `?content_type=profit_claim_video`.
- `GET /reports/summary` includes counts of profit-claim videos and evidence classes.
- Only videos classified as profit claims or mixed profit/loss result claims are accepted into the research store; unrelated posts, loss-only posts and strategy-only tutorials are skipped. The system retains source URL/title/language/date, a one-way text fingerprint, extracted strategy fields and compact evidence. It does **not** retain submitted transcripts or video files. Existing transcript text in the SQLite source table is cleared by the migration; source metadata, fingerprints, strategy hypotheses and backtests remain.
- Promotional claims such as guaranteed returns, no-risk offers and paid signal groups are flagged separately. A flag is a review warning, not an automatic fraud finding.

The discovery catalogue now supplies multilingual profit-result search phrases for all five market groups. YouTube daily discovery uses profit-result-focused terms rather than generic strategy-tutorial terms. This classifier is a transparent multilingual keyword triage layer, not semantic understanding. It can miss slang, speech-only claims and languages not represented in its dictionaries. A TikTok-wide automatic feed is not bundled: collection still requires an approved/authorized API or a lawful provider route. No scraper, login automation or access-control bypass is used.


## Global TikTok source feasibility (2026-12-24)

A complete global organic-video feed is an access/provider problem, not a missing scraper function. The integration decision is:

1. **TikTok Research API:** it can query public video content and includes voice-to-text/subtitle fields, but TikTok restricts Research Tools to approved independent/non-profit research. It is not a route for this commercial/creator-oriented project unless the project independently qualifies and receives written approval. Official docs: https://developers.tiktok.com/products/research-api/ and https://developers.tiktok.com/docs/en/research-api-get-started/
2. **TikTok Display API:** the `video.list` endpoint returns public videos for the account that authorized the app with `video.list`; it does not search arbitrary creators. Official docs: https://developers.tiktok.com/docs/en/tiktok-api-v2-video-list/ and https://developers.tiktok.com/docs/en/display-api-get-started/
3. **Meltwater Listening API — candidate for discovery only:** TikTok is listed as an earned-media source. The API can search a saved search, filter by source/language, and export TikTok URLs, short text snippets, hashtags and engagement fields. However the documented `content.body` for non-Facebook/Instagram social sources is limited to the first 140 characters; the documented earned-TikTok fields include likes/comments/shares/engagement but not the `views` metric. This can surface candidate URLs but is not enough by itself to reliably extract the strategy shown in the full video. It requires a Meltwater account, API token, saved search and a contract/package that permits the intended analysis and retention. Docs: https://developer.meltwater.com/guides/listening/searching-mentions/ and https://developer.meltwater.com/api-reference/templates/api-json/
4. **Exolyt:** it offers TikTok exports, but its current terms prohibit systematic extraction to build a separate dataset without prior written authorization. It is not treated as an approved backend source absent that written permission. Terms: https://exolyt.com/terms

Therefore no provider is silently assumed or scraped. The provider adapter must supply actual video URLs and enough permitted content to classify and analyze the video; a short caption-only hit is a discovery lead, not a completed video analysis. Full strategy extraction still requires a lawful source of the video's accessible speech/captions or an authorized transcript/video input. Coverage must be reported as partial until that source is connected.


## TikTok global video-source feasibility and provider gate (2026-12-24)

The first practical commercial candidate identified is **Data365 TikTok API**. Its vendor documentation advertises keyword/hashtag search, public video-level data, captions/subtitles and engagement fields, with up to 300 posts per search request and a 14-day trial. Data365 also explicitly states it is independent and not affiliated with TikTok. These are vendor claims, not yet verified in our own account or a contract. Before activation, obtain written confirmation of:
- exact availability and quality of speech-to-text/subtitle text for the videos we need;
- search pagination, regional/language coverage, freshness and historical limits;
- permission for automated commercial analysis and our derived strategy records; the published Data365 Terms of Service currently grant API use only for the customer's internal commercial purposes and prohibit sublicensing/resale and use to develop competing products/services. A public SaaS or redistributed product must not use this API unless Data365 gives written permission or amended terms;
- retention, deletion, attribution and redistribution obligations;
- trial/paid quotas and total expected cost.

Published pricing describes 7 credits per search request, 1 credit per returned post, and 5 credits per post with comments. For illustration, one search returning 100 posts without comments is approximately 107 credits; requesting comments for all 100 is approximately 507 credits. These are vendor-published billing examples, not a cost quote.\n\nReferences: https://data365.co/es/tiktok, https://data365.co/es/presentation, and https://data365.co/es/terms (internal-use-only licence and restrictions).

A second candidate is **Meltwater TikTok Mentions & Discovery**, which is described as using TikTok's Mentions and Discovery API for organic video discovery and trend/hashtag monitoring. It may be useful for discovering candidate URLs, but we have not verified that its API returns full speech/transcripts suitable for strategy extraction. A contract/API confirmation is required. Reference: https://www.meltwater.com/en/press-releases/meltwater-joins-tiktok-marketing-partners-program

The official TikTok Research API supports public video keyword queries and exposes `voice_to_text` when available, but requires approval for qualifying independent/non-commercial research. It is not assumed eligible for this commercial strategy product. References: https://developers.tiktok.com/products/research-api and https://developers.tiktok.com/docs/en/research-api-specs-query-videos

### Provider readiness endpoint
- `GET /sources/providers` — reports candidate provider status, documented capabilities, activation requirements and whether credentials are configured.
- API keys are never returned. A configured key does **not** mean a connector is implemented or active.
- Current status remains `connector_implemented: false` for the TikTok candidates until endpoint documentation, contractual permission and sample payloads are verified and integration tests pass.
- The dashboard displays this status and explicitly reports `global_coverage_claimed: false`.

No provider is being silently scraped or represented as connected. The next implementation gate is to obtain Data365 trial credentials plus its exact TikTok search and post endpoint documentation, validate one sample response including caption/transcript fields, and only then implement the API adapter. The video/transcript itself must still be discarded after analysis; retain only source URL, metadata, fingerprint and compact extracted evidence.
