from datetime import datetime, timezone
import json
from .db import connect
from .extractor import extract, text_hash
from .video_evidence import assess_video_text

def store_source(source, *, ingestion_route="user_submitted_unverified", authorization_reference=None):
    """Store a claim hypothesis with an explicit, server-assigned ingestion provenance."""
    digest = text_hash(source.text)
    extracted = extract(source.text, source.market)
    assessment = assess_video_text(source.title + "\n" + source.text, extracted)
    if assessment["content_type"] not in {"profit_claim_video", "mixed_result_claim"}:
        return {"accepted": False, "skipped_reason": "not_a_trade_profit_claim",
                "video_assessment": assessment}
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        cur = db.execute("""INSERT INTO sources(
            platform,url,title,language,market,captured_at,text_hash,raw_text,
            ingestion_route,authorization_reference)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (source.platform, source.url, source.title, source.language, source.market,
             now, digest, "", ingestion_route, authorization_reference))
        source_id = cur.lastrowid
        cur = db.execute("""INSERT INTO strategies(source_id,name,market,instruments,timeframe,direction,
            indicators,entry_clues,exit_clues,confidence,strategy_families,backtest_support)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (source_id, extracted["name"], extracted["market"], json.dumps(extracted["instruments"]),
             extracted["timeframe"], extracted["direction"], json.dumps(extracted["indicators"]),
             json.dumps(extracted["entry_clues"]), json.dumps(extracted["exit_clues"]), extracted["confidence"],
             json.dumps(extracted["strategy_families"]), extracted["backtest_support"]))
        strategy_id = cur.lastrowid
        db.execute("""INSERT INTO source_assessments(
            source_id,content_type,claimed_outcome,profit_claim_terms,loss_claim_terms,
            numeric_claims_unverified,promotion_flags,trade_context_score,strategy_detail_score,
            claim_strength,requires_independent_verification)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (source_id, assessment["content_type"], assessment["claimed_outcome"],
             json.dumps(assessment["profit_claim_terms"]), json.dumps(assessment["loss_claim_terms"]),
             json.dumps(assessment["numeric_claims_unverified"]), json.dumps(assessment["promotion_flags"]),
             assessment["trade_context_score"], assessment["strategy_detail_score"],
             assessment["claim_strength"], int(assessment["requires_independent_verification"])))
        db.commit()
    return {"accepted": True, "source_id": source_id, "strategy_id": strategy_id, **extracted,
            "ingestion_route": ingestion_route,
            "authorization_reference": authorization_reference,
            "video_assessment": assessment, "validation_status": "untested"}
