from app.batch import store_source
from app.db import connect, init_db
from app.schemas import SourceIn

def test_source_ingest_keeps_strategy_evidence_not_transcript(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", tmp_path / "evidence.sqlite3")
    init_db()
    result = store_source(SourceIn(
        platform="tiktok", url="https://www.tiktok.com/@trader/video/123",
        title="XAUUSD profit result", market="gold",
        text="XAUUSD gold trading made $450 profit today. 1h breakout with RSI and ATR stop loss."
    ))
    assert result["video_assessment"]["content_type"] == "profit_claim_video"
    assert result["video_assessment"]["verified_profit"] is False
    with connect() as db:
        source = db.execute("SELECT raw_text,text_hash FROM sources WHERE id=?",
                            (result["source_id"],)).fetchone()
        evidence = db.execute("SELECT content_type,numeric_claims_unverified FROM source_assessments WHERE source_id=?",
                              (result["source_id"],)).fetchone()
    assert source["raw_text"] == ""
    assert len(source["text_hash"]) == 64
    assert evidence["content_type"] == "profit_claim_video"
    assert "$450" in evidence["numeric_claims_unverified"]


def test_non_profit_video_is_skipped_and_not_persisted(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", tmp_path / "skipped.sqlite3")
    init_db()
    result = store_source(SourceIn(
        platform="tiktok", url="https://www.tiktok.com/@trader/video/789",
        title="Trading strategy tutorial", market="gold",
        text="XAUUSD 4h breakout using RSI and ATR stop loss, wait for candle close."
    ))
    assert result["accepted"] is False
    assert result["skipped_reason"] == "not_a_trade_profit_claim"
    with connect() as db:
        count = db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    assert count == 0
