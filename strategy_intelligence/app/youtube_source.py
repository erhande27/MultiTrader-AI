"""Official YouTube Data API v3 discovery adapter.

Searches public video metadata only. It does not download videos or transcripts.
The user must supply their own API key and comply with YouTube API terms.
"""
import os
import httpx
from .schemas import SourceIn
from .sources import CollectionQuery

YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_TERMS = "https://www.youtube.com/t/terms"
YOUTUBE_API_DOCS = "https://developers.google.com/youtube/v3/docs/search/list"

class YouTubeDataApiAdapter:
    name = "youtube_data_api"
    authorization_reference = YOUTUBE_API_DOCS

    def __init__(self, api_key: str | None = None, client=None):
        self.api_key = (api_key if api_key is not None else os.getenv("GTSI_YOUTUBE_API_KEY", "")).strip()
        self.client = client or httpx.Client(timeout=15.0)

    @property
    def authorized(self) -> bool:
        # An API key supplied by the user enables access; it does not waive YouTube terms.
        return bool(self.api_key)

    def collect(self, query: CollectionQuery) -> list[SourceIn]:
        if not self.authorized:
            raise PermissionError("Set GTSI_YOUTUBE_API_KEY to use the official YouTube Data API.")
        if not query.terms:
            raise ValueError("At least one search term is required.")
        records: list[SourceIn] = []
        seen: set[str] = set()
        per_term = max(1, min(25, query.limit))
        for term in query.terms[:5]:
            response = self.client.get(
                YOUTUBE_SEARCH_URL,
                params={
                    "key": self.api_key,
                    "part": "snippet",
                    "type": "video",
                    "q": term,
                    "maxResults": per_term,
                    "order": "relevance",
                    "relevanceLanguage": query.languages[0] if query.languages else "en",
                },
            )
            response.raise_for_status()
            payload = response.json()
            for item in payload.get("items", []):
                video_id = (item.get("id") or {}).get("videoId")
                snippet = item.get("snippet") or {}
                if not video_id or video_id in seen:
                    continue
                title = (snippet.get("title") or "").strip()
                description = (snippet.get("description") or "").strip()
                text = "\n".join(part for part in (title, description) if part).strip()
                if len(text) < 10:
                    continue
                seen.add(video_id)
                records.append(SourceIn(
                    platform="youtube",
                    url=f"https://www.youtube.com/watch?v={video_id}",
                    title=title[:300],
                    language=(snippet.get("defaultLanguage") or snippet.get("defaultAudioLanguage") or "und")[:12],
                    market=query.market,
                    text=text[:30000],
                ))
                if len(records) >= query.limit:
                    return records
        return records[:query.limit]

    def close(self):
        close = getattr(self.client, "close", None)
        if callable(close):
            close()
