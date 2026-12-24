"""Opt-in daily collection from official YouTube public metadata API."""
import os
from datetime import datetime, timezone
from .db import connect
from .sources import AdapterRegistry, CollectionQuery
from .youtube_source import YouTubeDataApiAdapter
from .batch import store_source

DEFAULT_TERMS = {
    "gold": ["XAUUSD trading profit result", "gold trade PnL today", "altın işlem kazancı"],
    "forex": ["forex trading profit result", "EURUSD trade PnL", "forex işlem kazancı"],
    "crypto": ["crypto trading profit result", "BTC trade PnL today", "kripto işlem kazancı"],
    "equities": ["stock trading profit result", "day trading PnL", "hisse işlem kazancı"],
    "futures": ["futures trading profit result", "ES NQ trade PnL", "vadeli işlem kazancı"],
}

def youtube_collection_configured(env=None) -> bool:
    env = os.environ if env is None else env
    return (
        env.get("GTSI_YOUTUBE_COLLECTION_ENABLED", "false").lower() == "true"
        and bool(env.get("GTSI_YOUTUBE_API_KEY", "").strip())
    )

def collect_youtube_daily(adapter=None, store=store_source, env=None):
    env = os.environ if env is None else env
    if not youtube_collection_configured(env):
        return {"enabled": False, "reason": "youtube_collection_disabled_or_unconfigured"}
    adapter = adapter or YouTubeDataApiAdapter(api_key=env.get("GTSI_YOUTUBE_API_KEY"))
    registry = AdapterRegistry()
    registry.register(adapter)
    markets = [x.strip() for x in env.get("GTSI_YOUTUBE_MARKETS", "gold,forex,crypto,equities,futures").split(",") if x.strip()]
    markets = [x for x in markets if x in DEFAULT_TERMS]
    limit = int(env.get("GTSI_YOUTUBE_COLLECTION_LIMIT", "5"))
    if not 1 <= limit <= 25:
        raise ValueError("GTSI_YOUTUBE_COLLECTION_LIMIT must be between 1 and 25.")
    languages = tuple(x.strip() for x in env.get("GTSI_YOUTUBE_LANGUAGES", "en,tr").split(",") if x.strip())
    results = []
    for market in markets:
        started = datetime.now(timezone.utc).isoformat()
        received = ingested = skipped = duplicates = 0
        failures = []
        status = "success"
        error = None
        try:
            records = registry.collect(adapter.name, CollectionQuery(
                market=market, terms=tuple(DEFAULT_TERMS[market]), languages=languages, limit=limit
            ))
            received = len(records)
            for index, source in enumerate(records):
                try:
                    stored = store(source)
                    if isinstance(stored, dict) and stored.get("accepted") is False:
                        skipped += 1
                    else:
                        ingested += 1
                except Exception as exc:
                    if "UNIQUE constraint failed" in str(exc):
                        duplicates += 1
                    else:
                        failures.append({"index": index, "error": str(exc)[:200]})
            if failures:
                status = "partial"
        except Exception as exc:
            status = "error"
            error = str(exc)[:300]
        finished = datetime.now(timezone.utc).isoformat()
        with connect() as db:
            db.execute(
                """INSERT INTO collection_runs
                (started_at,finished_at,provider,market,received,ingested,skipped,duplicates,failures,status,error)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (started, finished, adapter.name, market, received, ingested, skipped, duplicates,
                 len(failures), status, error),
            )
            db.commit()
        results.append({
            "market": market, "received": received, "ingested": ingested, "skipped": skipped,
            "duplicates": duplicates, "failures": failures, "status": status, "error": error,
        })
    close = getattr(adapter, "close", None)
    if callable(close):
        close()
    return {"enabled": True, "provider": adapter.name, "markets": results}
