import pytest
from app.sources import CollectionQuery
from app.youtube_source import YouTubeDataApiAdapter

class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def raise_for_status(self):
        return None
    def json(self):
        return self.payload

class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []
    def get(self, url, params):
        self.calls.append((url, params))
        return FakeResponse(self.payload)

def test_youtube_adapter_requires_user_api_key():
    adapter = YouTubeDataApiAdapter(api_key="", client=FakeClient({"items": []}))
    assert adapter.authorized is False
    with pytest.raises(PermissionError):
        adapter.collect(CollectionQuery(market="gold", terms=("gold trading",)))

def test_youtube_adapter_maps_public_video_metadata_and_deduplicates():
    payload = {"items": [
        {"id": {"videoId": "abc"}, "snippet": {
            "title": "Gold breakout strategy", "description": "XAUUSD H4 breakout with ATR stop.",
            "defaultLanguage": "en"
        }},
        {"id": {"videoId": "abc"}, "snippet": {
            "title": "Duplicate", "description": "Duplicate metadata."
        }},
        {"id": {"videoId": "def"}, "snippet": {
            "title": "Forex momentum strategy", "description": "EURUSD daily momentum notes.",
            "defaultLanguage": "en"
        }},
    ]}
    client = FakeClient(payload)
    adapter = YouTubeDataApiAdapter(api_key="test-key", client=client)
    results = adapter.collect(CollectionQuery(market="gold", terms=("gold strategy",), limit=10))
    assert len(results) == 2
    assert results[0].platform == "youtube"
    assert results[0].url == "https://www.youtube.com/watch?v=abc"
    assert "XAUUSD" in results[0].text
    assert client.calls[0][1]["type"] == "video"

def test_youtube_adapter_respects_result_limit():
    payload = {"items": [
        {"id": {"videoId": str(i)}, "snippet": {"title": f"Strategy {i}", "description": "A public strategy description."}}
        for i in range(4)
    ]}
    adapter = YouTubeDataApiAdapter(api_key="test-key", client=FakeClient(payload))
    results = adapter.collect(CollectionQuery(market="forex", terms=("forex",), limit=2))
    assert len(results) == 2


def test_collection_endpoint_is_disabled_without_server_key(monkeypatch):
    from fastapi import HTTPException
    from app.main import collect_youtube
    from app.schemas import YouTubeCollectionRequest
    monkeypatch.delenv("GTSI_YOUTUBE_API_KEY", raising=False)
    with pytest.raises(HTTPException) as error:
        collect_youtube(YouTubeCollectionRequest(market="gold", terms=["gold trading"]))
    assert error.value.status_code == 503
