import pytest
from app.sources import AdapterRegistry, CollectionQuery, ingest_collected
from app.schemas import SourceIn

class DemoAdapter:
    name = "licensed_demo"
    authorized = True
    authorization_reference = "https://provider.example/terms"
    def collect(self, query):
        return [
            SourceIn(platform="licensed_demo", market=query.market,
                     text="XAUUSD 4h buy breakout with RSI and ATR stop loss; made $100 profit."),
            SourceIn(platform="licensed_demo", market=query.market,
                     text="EURUSD 1h sell pullback with MACD stop loss; earned $80 profit.")
        ]

class UnauthorizedAdapter:
    name = "unapproved"
    authorized = False
    def collect(self, query):
        return []

def test_registry_requires_explicit_authorization():
    registry = AdapterRegistry()
    with pytest.raises(PermissionError):
        registry.register(UnauthorizedAdapter())

def test_collection_is_bounded_and_registered():
    registry = AdapterRegistry()
    registry.register(DemoAdapter())
    query = CollectionQuery(market="gold", terms=("XAUUSD",), limit=1)
    records = registry.collect("licensed_demo", query)
    assert len(records) == 1
    assert records[0].market == "gold"

def test_ingest_report_tracks_success_and_duplicates():
    registry = AdapterRegistry()
    registry.register(DemoAdapter())
    calls = 0
    def store(source):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("UNIQUE constraint failed: sources.text_hash")
    report = ingest_collected(registry, "licensed_demo",
                              CollectionQuery(market="gold", terms=("gold",)), store)
    assert report["received"] == 2
    assert report["ingested"] == 1
    assert report["duplicates"] == 1


def test_registry_requires_authorization_reference():
    class MissingReferenceAdapter:
        name = "missing_reference"
        authorized = True
        def collect(self, query):
            return []
    registry = AdapterRegistry()
    with pytest.raises(ValueError):
        registry.register(MissingReferenceAdapter())
