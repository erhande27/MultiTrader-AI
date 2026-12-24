import json
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv("GTSI_DB_PATH", "gtsi.sqlite3"))

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY, platform TEXT NOT NULL, url TEXT,
            title TEXT, language TEXT, market TEXT, captured_at TEXT NOT NULL,
            text_hash TEXT NOT NULL UNIQUE, raw_text TEXT NOT NULL,
            ingestion_route TEXT NOT NULL DEFAULT 'legacy_unclassified',
            authorization_reference TEXT
        );
        CREATE TABLE IF NOT EXISTS strategies (
            id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL,
            name TEXT NOT NULL, market TEXT NOT NULL, instruments TEXT NOT NULL,
            timeframe TEXT, direction TEXT, indicators TEXT NOT NULL,
            entry_clues TEXT NOT NULL, exit_clues TEXT NOT NULL,
            confidence REAL NOT NULL, validation_status TEXT NOT NULL DEFAULT 'untested',
            strategy_families TEXT NOT NULL DEFAULT '[]',
            backtest_support TEXT NOT NULL DEFAULT 'not_yet_supported',
            FOREIGN KEY(source_id) REFERENCES sources(id)
        );
        CREATE TABLE IF NOT EXISTS collection_runs (
            id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT NOT NULL,
            provider TEXT NOT NULL, market TEXT NOT NULL, received INTEGER NOT NULL,
            ingested INTEGER NOT NULL, skipped INTEGER NOT NULL DEFAULT 0,
            duplicates INTEGER NOT NULL, failures INTEGER NOT NULL,
            status TEXT NOT NULL, error TEXT
        );
        CREATE TABLE IF NOT EXISTS backtests (
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, market TEXT NOT NULL,
            symbol TEXT NOT NULL, timeframe TEXT NOT NULL, config TEXT NOT NULL,
            metrics TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS source_assessments (
            source_id INTEGER PRIMARY KEY, content_type TEXT NOT NULL,
            claimed_outcome TEXT NOT NULL, profit_claim_terms TEXT NOT NULL,
            loss_claim_terms TEXT NOT NULL, numeric_claims_unverified TEXT NOT NULL,
            promotion_flags TEXT NOT NULL, trade_context_score REAL NOT NULL,
            strategy_detail_score REAL NOT NULL, claim_strength TEXT NOT NULL,
            requires_independent_verification INTEGER NOT NULL,
            FOREIGN KEY(source_id) REFERENCES sources(id)
        );
        """)
        source_columns = {row[1] for row in db.execute("PRAGMA table_info(sources)").fetchall()}
        if "ingestion_route" not in source_columns:
            db.execute("ALTER TABLE sources ADD COLUMN ingestion_route TEXT NOT NULL DEFAULT 'legacy_unclassified'")
        if "authorization_reference" not in source_columns:
            db.execute("ALTER TABLE sources ADD COLUMN authorization_reference TEXT")
        columns = {row[1] for row in db.execute("PRAGMA table_info(strategies)").fetchall()}
        if "strategy_families" not in columns:
            db.execute("ALTER TABLE strategies ADD COLUMN strategy_families TEXT NOT NULL DEFAULT '[]'")
        if "backtest_support" not in columns:
            db.execute("ALTER TABLE strategies ADD COLUMN backtest_support TEXT NOT NULL DEFAULT 'not_yet_supported'")
        collection_columns = {row[1] for row in db.execute("PRAGMA table_info(collection_runs)").fetchall()}
        if "skipped" not in collection_columns:
            db.execute("ALTER TABLE collection_runs ADD COLUMN skipped INTEGER NOT NULL DEFAULT 0")
        # Keep provenance and extracted hypotheses, not bulk video transcripts.
        db.execute("UPDATE sources SET raw_text='' WHERE raw_text IS NOT NULL AND raw_text<>''")
        db.commit()

def json_load(value):
    return json.loads(value)
