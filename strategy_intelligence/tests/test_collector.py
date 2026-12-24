from app.collector import youtube_collection_configured, collect_youtube_daily

def test_youtube_collection_requires_explicit_enable_and_key():
    assert youtube_collection_configured({}) is False
    assert youtube_collection_configured({"GTSI_YOUTUBE_COLLECTION_ENABLED": "true"}) is False
    assert youtube_collection_configured({
        "GTSI_YOUTUBE_COLLECTION_ENABLED": "true", "GTSI_YOUTUBE_API_KEY": "key"
    }) is True

def test_daily_collector_stays_off_without_opt_in():
    assert collect_youtube_daily(env={}) == {
        "enabled": False, "reason": "youtube_collection_disabled_or_unconfigured"
    }

def test_daily_collector_uses_only_configured_markets_and_persists_results(tmp_path, monkeypatch):
    from app import db
    db_path = tmp_path / "collector.sqlite3"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    class FakeAdapter:
        name = "youtube_data_api"
        authorized = True
        authorization_reference = "https://developers.google.com/youtube/v3/docs/search/list"
        def collect(self, query):
            assert query.market == "gold"
            return []
    result = collect_youtube_daily(
        adapter=FakeAdapter(),
        env={
            "GTSI_YOUTUBE_COLLECTION_ENABLED": "true",
            "GTSI_YOUTUBE_API_KEY": "key",
            "GTSI_YOUTUBE_MARKETS": "gold",
            "GTSI_YOUTUBE_COLLECTION_LIMIT": "3",
        },
    )
    assert result["enabled"] is True
    assert result["markets"][0]["status"] == "success"
    with db.connect() as connection:
        row = connection.execute("SELECT market,status FROM collection_runs").fetchone()
    assert row["market"] == "gold"
    assert row["status"] == "success"


def test_daily_collector_records_non_profit_results_as_skipped(tmp_path, monkeypatch):
    from app import db
    from app.schemas import SourceIn
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "skipped-collector.sqlite3")
    db.init_db()

    class FakeAdapter:
        name = "youtube_data_api"
        authorized = True
        authorization_reference = "https://developers.google.com/youtube/v3/docs/search/list"
        def collect(self, query):
            return [SourceIn(platform="youtube", market=query.market,
                             text="XAUUSD gold trading strategy tutorial with RSI and ATR stop loss.")]

    result = collect_youtube_daily(
        adapter=FakeAdapter(),
        store=lambda source: {"accepted": False, "skipped_reason": "not_a_trade_profit_claim"},
        env={
            "GTSI_YOUTUBE_COLLECTION_ENABLED": "true",
            "GTSI_YOUTUBE_API_KEY": "key",
            "GTSI_YOUTUBE_MARKETS": "gold",
            "GTSI_YOUTUBE_COLLECTION_LIMIT": "3",
        },
    )
    assert result["markets"][0]["received"] == 1
    assert result["markets"][0]["ingested"] == 0
    assert result["markets"][0]["skipped"] == 1
    with db.connect() as connection:
        row = connection.execute("SELECT skipped FROM collection_runs").fetchone()
    assert row["skipped"] == 1
