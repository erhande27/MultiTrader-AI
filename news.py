"""Fast, timestamp-aware RSS/Atom news ingestion for the paper trading team."""
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

URL = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={}&region=US&lang=en-US"
BAD = ("bankruptcy", "fraud", "hack", "hacked", "lawsuit", "investigation", "probe", "crash",
       "plunge", "plunges", "downgrade", "downgraded", "sanctions", "default", "recall",
       "delisting", "war")
PATTERN = re.compile(r"\\b(" + "|".join(BAD) + r")\\b", re.IGNORECASE)
# Intraday trading should not treat yesterday's headline as breaking news.
MAX_AGE = 6 * 3600


def _local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element, names):
    for child in element.iter():
        if _local_name(child.tag) in names:
            return "".join(child.itertext()).strip()
    return ""


def _published(value):
    if not value:
        raise ValueError("missing publication time")
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("publication time has no timezone")
    return parsed.timestamp()


def parse(xml, now):
    """Return unique RSS/Atom headlines published within the last six hours."""
    root = ET.fromstring(xml)
    titles, seen = [], set()
    for item in root.iter():
        tag = _local_name(item.tag)
        if tag not in ("item", "entry"):
            continue
        title = _child_text(item, {"title"})
        published = _child_text(item, {"pubdate", "published", "updated"})
        try:
            age = now - _published(published)
        except (TypeError, ValueError, OverflowError):
            continue
        normalized = " ".join(title.casefold().split())
        if title and 0 <= age <= MAX_AGE and normalized not in seen:
            seen.add(normalized)
            titles.append(title)
    return titles


def download(symbol):
    request = urllib.request.Request(
        URL.format(urllib.parse.quote(symbol, safe="")),
        headers={"User-Agent": "MultiTraderAI/1.0 (market news reader)"})
    with urllib.request.urlopen(request, timeout=8) as response:
        return response.read(1_000_000)


def check(symbol, now, get=download):
    """(status, headline_count, negative_headlines); status: OK, OLUMSUZ, YOK."""
    try:
        titles = parse(get(symbol), now)
    except Exception:
        return "YOK", 0, []
    bad = [title for title in titles if PATTERN.search(title)]
    return ("OLUMSUZ" if len(bad) >= 2 else "OK"), len(titles), bad[:2]
