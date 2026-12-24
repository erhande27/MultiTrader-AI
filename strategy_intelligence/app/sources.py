"""Provider-neutral ingestion adapters.

Adapters must be implemented against an approved API, licensed feed, or user-provided
export. This module deliberately performs no network access and has no TikTok scraper.
"""
from dataclasses import dataclass
from itertools import islice
from typing import Iterable, Protocol
from .schemas import SourceIn

@dataclass(frozen=True)
class CollectionQuery:
    market: str
    terms: tuple[str, ...]
    languages: tuple[str, ...] = ("en", "tr")
    limit: int = 25

class SourceAdapter(Protocol):
    name: str
    authorized: bool
    authorization_reference: str

    def collect(self, query: CollectionQuery) -> Iterable[SourceIn]:
        """Return normalized source records from an authorized provider."""

class AdapterRegistry:
    def __init__(self):
        self._adapters: dict[str, SourceAdapter] = {}

    def register(self, adapter: SourceAdapter) -> None:
        name = getattr(adapter, "name", "").strip().lower()
        if not name:
            raise ValueError("Adapter must have a non-empty name.")
        if not getattr(adapter, "authorized", False):
            raise PermissionError("Adapter must explicitly declare authorized=True.")
        if not getattr(adapter, "authorization_reference", "").strip():
            raise ValueError("Adapter must provide an authorization reference or provider terms URL.")
        if name in self._adapters:
            raise ValueError(f"Adapter already registered: {name}")
        self._adapters[name] = adapter

    def names(self) -> list[str]:
        return sorted(self._adapters)

    def collect(self, name: str, query: CollectionQuery) -> list[SourceIn]:
        if name not in self._adapters:
            raise KeyError(f"Unknown source adapter: {name}")
        if not 1 <= query.limit <= 100:
            raise ValueError("Collection limit must be between 1 and 100.")
        records = list(self._adapters[name].collect(query))
        if len(records) > query.limit:
            records = records[:query.limit]
        return records

def ingest_collected(registry: AdapterRegistry, name: str, query: CollectionQuery, store):
    """Run one bounded collection cycle; preserve per-record errors and deduplicate via store."""
    report = {"adapter": name, "received": 0, "ingested": 0, "skipped": 0, "duplicates": 0, "failures": []}
    for index, source in enumerate(registry.collect(name, query)):
        report["received"] += 1
        try:
            result = store(source)
            if isinstance(result, dict) and result.get("accepted") is False:
                report["skipped"] += 1
            else:
                report["ingested"] += 1
        except Exception as exc:
            if "UNIQUE constraint failed" in str(exc):
                report["duplicates"] += 1
            else:
                report["failures"].append({"index": index, "error": str(exc)[:200]})
    return report
