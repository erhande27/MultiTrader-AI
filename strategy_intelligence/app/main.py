from datetime import datetime, timezone
import json
from fastapi import FastAPI, HTTPException
from .db import connect, init_db
from .schemas import SourceIn, BreakoutRequest
from .extractor import extract, text_hash
from .backtest import run_breakout

app = FastAPI(title="Global Trade Strategy Intelligence", version="0.1.0",
              description="Research-only strategy discovery and validation. No trade execution.")

@app.on_event("startup")
def startup():
    init_db()

@app.get("/health")
def health():
    return {"ok": True, "service": "gtsi", "version": "0.1.0", "mode": "research_only"}

@app.post("/sources/ingest")
def ingest(source: SourceIn):
    digest = text_hash(source.text)
    extracted = extract(source.text, source.market)
    now = datetime.now(timezone.utc).isoformat()
    try:
        with connect() as db:
            cur = db.execute("""INSERT INTO sources(platform,url,title,language,market,captured_at,text_hash,raw_text)
                VALUES(?,?,?,?,?,?,?,?)""",
                (source.platform, source.url, source.title, source.language, source.market, now, digest, source.text))
            source_id = cur.lastrowid
            cur = db.execute("""INSERT INTO strategies(source_id,name,market,instruments,timeframe,direction,
                indicators,entry_clues,exit_clues,confidence) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (source_id, extracted["name"], extracted["market"], json.dumps(extracted["instruments"]),
                 extracted["timeframe"], extracted["direction"], json.dumps(extracted["indicators"]),
                 json.dumps(extracted["entry_clues"]), json.dumps(extracted["exit_clues"]), extracted["confidence"]))
            strategy_id = cur.lastrowid
            db.commit()
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise HTTPException(409, "This exact source text has already been ingested.")
        raise
    return {"source_id": source_id, "strategy_id": strategy_id, **extracted,
            "validation_status": "untested", "note": "Extraction is a hypothesis, not a verified trading rule."}

@app.get("/strategies")
def strategies(limit: int = 100):
    if not 1 <= limit <= 500:
        raise HTTPException(400, "limit must be between 1 and 500")
    with connect() as db:
        rows = db.execute("SELECT * FROM strategies ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "instruments": json.loads(r["instruments"]),
             "indicators": json.loads(r["indicators"]), "entry_clues": json.loads(r["entry_clues"]),
             "exit_clues": json.loads(r["exit_clues"])} for r in rows]

@app.post("/backtests/breakout")
def backtest(request: BreakoutRequest):
    bars = [b.model_dump() for b in request.bars]
    if any(b["high"] < max(b["open"], b["close"], b["low"]) or
           b["low"] > min(b["open"], b["close"], b["high"]) for b in bars):
        raise HTTPException(422, "Invalid OHLC candle bounds.")
    payload = request.model_dump()
    result = run_breakout(payload)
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
    return {"sources": sources, "strategies": strategies_count, "backtests": tests,
            "strategies_by_market": {r["market"]: r["n"] for r in markets}}
