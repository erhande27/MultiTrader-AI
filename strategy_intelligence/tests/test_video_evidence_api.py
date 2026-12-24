import sqlite3
from fastapi.testclient import TestClient
from app import db, main

def test_evidence_api_exposes_claims_without_transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "api-evidence.sqlite3")
    with TestClient(main.app) as client:
        response = client.post("/sources/ingest", json={
            "platform": "tiktok",
            "url": "https://www.tiktok.com/@trader/video/456",
            "title": "Gold trade profit result",
            "language": "en",
            "market": "gold",
            "text": "XAUUSD gold trading made $250 profit. 1h breakout with RSI and ATR stop loss."
        })
        assert response.status_code == 200
        evidence = client.get("/sources/evidence?content_type=profit_claim_video")
        assert evidence.status_code == 200
        assert len(evidence.json()) == 1
        assert evidence.json()[0]["verified_profit"] is False
        assert evidence.json()[0]["ingestion_route"] == "user_submitted_unverified"
        assert evidence.json()[0]["authorization_reference"] is None
        assert "$250" in evidence.json()[0]["numeric_claims_unverified"]
        summary = client.get("/reports/summary").json()
        assert summary["profit_claim_videos"] == 1
        assert summary["sources_by_ingestion_route"] == {"user_submitted_unverified": 1}

def test_database_migration_clears_legacy_transcript_text(tmp_path, monkeypatch):
    path = tmp_path / "legacy-source.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("""CREATE TABLE sources (
        id INTEGER PRIMARY KEY, platform TEXT NOT NULL, url TEXT, title TEXT,
        language TEXT, market TEXT, captured_at TEXT NOT NULL,
        text_hash TEXT NOT NULL UNIQUE, raw_text TEXT NOT NULL
    )""")
    connection.execute(
        "INSERT INTO sources VALUES(1,'tiktok','https://tiktok.com/v/1','old','en','gold','2026-01-01','abc','full transcript text')"
    )
    connection.commit()
    connection.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init_db()
    with db.connect() as migrated:
        row = migrated.execute("SELECT raw_text,ingestion_route,authorization_reference FROM sources WHERE id=1").fetchone()
    assert row["raw_text"] == ""
    assert row["ingestion_route"] == "legacy_unclassified"
    assert row["authorization_reference"] is None
