from app.batch import store_source
from app.db import init_db, DB_PATH
from app.schemas import SourceIn

def test_store_source_persists_source_and_strategy(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", tmp_path / "test.sqlite3")
    init_db()
    item = SourceIn(platform="manual", title="Example", market="gold",
                    text="XAUUSD 4h buy breakout made $120 profit using RSI and ATR stop loss target 2R.")
    result = store_source(item)
    assert result["validation_status"] == "untested"
    assert result["market"] == "gold"
    assert "breakout" in result["strategy_families"]
    assert result["backtest_support"] == "prototype_available"
