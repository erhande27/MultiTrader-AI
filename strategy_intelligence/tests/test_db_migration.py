import sqlite3
from app import db

def test_existing_strategy_table_gets_family_columns(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE strategies (
            id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL, name TEXT NOT NULL,
            market TEXT NOT NULL, instruments TEXT NOT NULL, timeframe TEXT,
            direction TEXT, indicators TEXT NOT NULL, entry_clues TEXT NOT NULL,
            exit_clues TEXT NOT NULL, confidence REAL NOT NULL,
            validation_status TEXT NOT NULL DEFAULT 'untested'
        );
    """)
    connection.commit()
    connection.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init_db()
    with db.connect() as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(strategies)")}
    assert "strategy_families" in columns
    assert "backtest_support" in columns
