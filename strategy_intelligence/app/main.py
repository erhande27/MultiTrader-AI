from datetime import datetime, timezone
import json
from fastapi import FastAPI, HTTPException
import httpx
from fastapi.responses import FileResponse
from pathlib import Path
from .db import connect, init_db
from .schemas import SourceIn, BreakoutRequest, StrategyBacktestRequest, YouTubeCollectionRequest
from .batch import store_source
from .discovery import build_query_catalog
from .backtest import run_breakout
from .strategy_backtests import run_strategy_backtest
from .walk_forward import run_rolling_validation
from .evaluation import evaluate_metrics
from .ranking import rank_backtests
from .scheduler import start_report_scheduler, stop_report_scheduler
from .market_validation import validation_profiles, assess_market_context
from .sources import AdapterRegistry, CollectionQuery
from .youtube_source import YouTubeDataApiAdapter
from .collector import collect_youtube_daily
from .reference_data import fetch_reference_rate
from .kraken_data import fetch_kraken_ohlc
from .market_data_catalog import market_data_catalog
from .provider_readiness import provider_readiness

app = FastAPI(title="Global Trade Strategy Intelligence", version="1.1.0",
              description="Research-only strategy discovery and validation. No trade execution.")

report_scheduler = None

@app.on_event("startup")
def startup():
    global report_scheduler
    init_db()
    report_scheduler = start_report_scheduler()

@app.on_event("shutdown")
def shutdown():
    stop_report_scheduler(report_scheduler)

@app.get("/", include_in_schema=False)
@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).with_name("dashboard.html"))

@app.get("/health")
def health():
    return {"ok": True, "service": "gtsi", "version": "1.1.0", "mode": "research_only"}

@app.get("/sources/providers")
def source_provider_readiness():
    """Expose candidate TikTok source status without leaking credentials or implying coverage."""
    return provider_readiness()


@app.get("/market-data/catalog")
def market_data_coverage_catalog():
    """Report provider coverage without implying that a market is backtest-ready."""
    return market_data_catalog()


@app.get("/reference-data/rate/{base}/{quote}")
def reference_exchange_rate(base: str, quote: str, date: str | None = None):
    """Fetch a keyless reference rate; never treated as tradable OHLCV or execution costs."""
    try:
        return fetch_reference_rate(base, quote, date)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(502, str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f"Reference-rate provider returned HTTP {exc.response.status_code}.")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach the reference-rate provider.")

@app.get("/market-data/kraken/ohlc")
def kraken_public_ohlc(pair: str, interval: int = 60, since: int | None = None):
    """Opt-in, keyless Kraken spot OHLC; never treated as execution-cost evidence."""
    try:
        return fetch_kraken_ohlc(pair, interval, since)
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(502, str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f"Kraken public market-data endpoint returned HTTP {exc.response.status_code}.")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach Kraken public market-data endpoint.")


@app.get("/discovery/catalog")
def discovery_catalog(markets: str | None = None):
    selected = [m.strip() for m in markets.split(",")] if markets else None
    try:
        return build_query_catalog(selected)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@app.post("/sources/ingest")
def ingest(source: SourceIn):
    try:
        result = store_source(source)
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise HTTPException(409, "This exact source text has already been ingested.")
        raise
    return {**result, "note": "Extraction is a hypothesis, not a verified trading rule."}

@app.post("/sources/ingest/batch")
def ingest_batch(sources: list[SourceIn]):
    if not 1 <= len(sources) <= 100:
        raise HTTPException(400, "Submit between 1 and 100 source records.")
    results, duplicates, skipped, failures = [], 0, 0, []
    for index, source in enumerate(sources):
        try:
            stored = store_source(source)
            if stored.get("accepted") is False:
                skipped += 1
            else:
                results.append({"index": index, **stored})
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                duplicates += 1
            else:
                failures.append({"index": index, "error": str(exc)[:200]})
    return {"received": len(sources), "ingested": len(results), "skipped": skipped,
            "duplicates": duplicates, "failures": failures, "items": results}

@app.get("/sources/evidence")
def source_evidence(limit: int = 100, content_type: str | None = None):
    if not 1 <= limit <= 500:
        raise HTTPException(400, "limit must be between 1 and 500")
    allowed = {"profit_claim_video", "loss_claim_video", "mixed_result_claim",
               "strategy_explanation", "trade_related_unclassified", "not_trade_related"}
    if content_type is not None and content_type not in allowed:
        raise HTTPException(400, "Unsupported content_type filter.")
    query = """SELECT s.id AS source_id,s.platform,s.url,s.title,s.language,s.market,
               s.captured_at,s.ingestion_route,s.authorization_reference,
               a.content_type,a.claimed_outcome,a.profit_claim_terms,
               a.loss_claim_terms,a.numeric_claims_unverified,a.promotion_flags,
               a.trade_context_score,a.strategy_detail_score,a.claim_strength,
               a.requires_independent_verification
               FROM sources s JOIN source_assessments a ON a.source_id=s.id"""
    params = []
    if content_type:
        query += " WHERE a.content_type=?"
        params.append(content_type)
    query += " ORDER BY s.id DESC LIMIT ?"
    params.append(limit)
    with connect() as db:
        rows = db.execute(query, params).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        for field in ("profit_claim_terms", "loss_claim_terms",
                      "numeric_claims_unverified", "promotion_flags"):
            item[field] = json.loads(item[field])
        item["verified_profit"] = False
        result.append(item)
    return result


@app.get("/strategies")
def strategies(limit: int = 100):
    if not 1 <= limit <= 500:
        raise HTTPException(400, "limit must be between 1 and 500")
    with connect() as db:
        rows = db.execute("SELECT * FROM strategies ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "instruments": json.loads(r["instruments"]),
             "indicators": json.loads(r["indicators"]), "entry_clues": json.loads(r["entry_clues"]),
             "exit_clues": json.loads(r["exit_clues"]),
             "strategy_families": json.loads(r["strategy_families"])} for r in rows]

@app.post("/backtests/breakout")
def backtest(request: BreakoutRequest):
    bars = [b.model_dump() for b in request.bars]
    if any(b["high"] < max(b["open"], b["close"], b["low"]) or
           b["low"] > min(b["open"], b["close"], b["high"]) for b in bars):
        raise HTTPException(422, "Invalid OHLC candle bounds.")
    payload = request.model_dump()
    result = run_breakout(payload)
    result["market_data_validation"] = assess_market_context(request.market, request.market_context)
    result["metrics"]["market_data_validation"] = result["market_data_validation"]
    result["evaluation"] = evaluate_metrics(result["metrics"])
    if not result["market_data_validation"]["ready"] or not result["market_data_validation"].get("simulation_complete", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("Market-specific simulation is incomplete; venue costs and lifecycle mechanics still require validation.")
    if not result["metrics"].get("comparison_grade_ready", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("Contract-aware quantity sizing is incomplete; normalized risk-unit results are exploratory and not comparison-grade.")
    if not result["metrics"].get("provider_cost_coverage_complete", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("One or more fills lack timestamp-covered provider execution-cost observations; legacy fallback is not validation-grade.")
    with connect() as db:
        db.execute("INSERT INTO backtests(created_at,market,symbol,timeframe,config,metrics) VALUES(?,?,?,?,?,?)",
                   (datetime.now(timezone.utc).isoformat(), request.market, request.symbol, request.timeframe,
                    json.dumps({k:v for k,v in payload.items() if k != "bars"}),
                    json.dumps(result["metrics"])))
        db.commit()
    return result

@app.get("/reports/summary")
def summary():
    with connect() as db:
        sources = db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        strategies_count = db.execute("SELECT COUNT(*) FROM strategies").fetchone()[0]
        tests = db.execute("SELECT COUNT(*) FROM backtests").fetchone()[0]
        markets = db.execute("SELECT market, COUNT(*) n FROM strategies GROUP BY market").fetchall()
        evidence = db.execute("SELECT content_type, COUNT(*) n FROM source_assessments GROUP BY content_type").fetchall()
        provenance = db.execute("SELECT ingestion_route, COUNT(*) n FROM sources GROUP BY ingestion_route").fetchall()
    return {"sources": sources, "strategies": strategies_count, "backtests": tests,
            "sources_by_ingestion_route": {r["ingestion_route"]: r["n"] for r in provenance},
            "video_evidence_by_type": {r["content_type"]: r["n"] for r in evidence},
            "profit_claim_videos": sum(r["n"] for r in evidence if r["content_type"] in ("profit_claim_video", "mixed_result_claim")),
            "strategies_by_market": {r["market"]: r["n"] for r in markets}}


@app.get("/reports/ranking")
def ranking(limit: int = 50):
    if not 1 <= limit <= 200:
        raise HTTPException(400, "limit must be between 1 and 200")
    with connect() as db:
        rows = db.execute(
            "SELECT id,created_at,market,symbol,timeframe,metrics FROM backtests ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return rank_backtests([dict(row) for row in rows])


@app.get("/validation/profiles")
def market_validation_profiles():
    return validation_profiles()


@app.post("/sources/collect/youtube")
def collect_youtube(request: YouTubeCollectionRequest):
    adapter = YouTubeDataApiAdapter()
    if not adapter.authorized:
        adapter.close()
        raise HTTPException(
            503,
            "YouTube collection is not configured. Set GTSI_YOUTUBE_API_KEY in the server environment.",
        )
    registry = AdapterRegistry()
    try:
        registry.register(adapter)
        records = registry.collect(
            adapter.name,
            CollectionQuery(
                market=request.market,
                terms=tuple(request.terms),
                languages=tuple(request.languages),
                limit=request.limit,
            ),
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f"YouTube Data API returned HTTP {exc.response.status_code}.")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach YouTube Data API.")
    finally:
        adapter.close()

    ingested, duplicates, skipped, failures = [], 0, 0, []
    for index, source in enumerate(records):
        try:
            stored = store_source(
                source,
                ingestion_route="authorized_provider_metadata_only",
                authorization_reference=adapter.authorization_reference,
            )
            if stored.get("accepted") is False:
                skipped += 1
            else:
                ingested.append({"index": index, **stored})
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                duplicates += 1
            else:
                failures.append({"index": index, "error": str(exc)[:200]})
    return {
        "provider": adapter.name,
        "authorization_reference": adapter.authorization_reference,
        "metadata_only": True,
        "transcripts_downloaded": False,
        "received": len(records),
        "ingested": len(ingested),
        "skipped": skipped,
        "duplicates": duplicates,
        "failures": failures,
        "items": ingested,
    }


@app.get("/reports/collections")
def collection_history(limit: int = 30):
    if not 1 <= limit <= 200:
        raise HTTPException(400, "limit must be between 1 and 200")
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM collection_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/sources/collect/youtube/daily")
def run_youtube_collection_now():
    try:
        result = collect_youtube_daily()
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return result


@app.post("/backtests/strategy")
def strategy_backtest(request: StrategyBacktestRequest):
    payload = request.model_dump()
    result = run_breakout(payload) if request.strategy_family == "breakout" else run_strategy_backtest(payload)
    result["metrics"]["strategy_family"] = request.strategy_family
    result["market_data_validation"] = assess_market_context(request.market, request.market_context)
    result["metrics"]["market_data_validation"] = result["market_data_validation"]
    result["evaluation"] = evaluate_metrics(result["metrics"])
    if not result["market_data_validation"]["ready"] or not result["market_data_validation"].get("simulation_complete", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("Market-specific simulation is incomplete; venue costs and lifecycle mechanics still require validation.")
    if not result["metrics"].get("provider_cost_coverage_complete", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("One or more fills lack timestamp-covered provider execution-cost observations; legacy fallback is not validation-grade.")
    with connect() as db:
        db.execute(
            "INSERT INTO backtests(created_at,market,symbol,timeframe,config,metrics) VALUES(?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), request.market, request.symbol, request.timeframe,
             json.dumps({k: v for k, v in payload.items() if k != "bars"}), json.dumps(result["metrics"])),
        )
        db.commit()
    return result


@app.post("/validation/rolling")
def rolling_validation(request: StrategyBacktestRequest):
    payload = request.model_dump()
    try:
        result = run_rolling_validation(payload, request.folds)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    market_readiness = assess_market_context(request.market, request.market_context)
    result["market_data_validation"] = market_readiness
    result["metrics"]["market_data_validation"] = market_readiness
    if not market_readiness["ready"] or not market_readiness.get("simulation_complete", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("Market-specific simulation is incomplete; venue costs and lifecycle mechanics still require validation.")
    if not result["metrics"].get("comparison_grade_ready", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("Contract-aware quantity sizing is incomplete; normalized risk-unit results are exploratory and not comparison-grade.")
    if not result["metrics"].get("provider_cost_coverage_complete", False):
        result["evaluation"]["status"] = "manual_review"
        result["evaluation"]["reasons"].append("One or more out-of-sample fills lack authorized, timestamp-covered provider execution-cost observations.")
    with connect() as db:
        db.execute(
            "INSERT INTO backtests(created_at,market,symbol,timeframe,config,metrics) VALUES(?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), request.market, request.symbol, request.timeframe,
             json.dumps({k: v for k, v in payload.items() if k not in ("bars", "order_flow_bars")}),
             json.dumps(result["metrics"])),
        )
        db.commit()
    return result
