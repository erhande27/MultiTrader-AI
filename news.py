"""
Haber filtresi (basit anahtar kelime; yapay zeka degildir).
Yalnizca alimi erteletebilir; tek basina asla al veya sat demez.
"""
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

URL = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={}&region=US&lang=en-US"
BAD = ("bankruptcy", "fraud", "hack", "hacked", "lawsuit", "investigation", "probe", "crash",
       "plunge", "plunges", "downgrade", "downgraded", "sanctions", "default", "recall",
       "delisting", "war")
PATTERN = re.compile(r"\b(" + "|".join(BAD) + r")\b", re.IGNORECASE)
MAX_AGE = 86400


def parse(xml, now):
    """Son 24 saatin basliklari."""
    titles = []
    for item in ET.fromstring(xml).iter("item"):
        try:
            age = now - parsedate_to_datetime(item.findtext("pubDate")).timestamp()
        except (TypeError, ValueError):
            continue
        if 0 <= age <= MAX_AGE:
            titles.append(item.findtext("title") or "")
    return titles


def download(symbol):
    request = urllib.request.Request(URL.format(urllib.parse.quote(symbol)),
                                     headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(1_000_000)


def check(symbol, now, get=download):
    """(durum, baslik sayisi, olumsuz basliklar). durum: OK, OLUMSUZ, YOK."""
    try:
        titles = parse(get(symbol), now)
    except Exception:
        return "YOK", 0, []
    bad = [t for t in titles if PATTERN.search(t)]
    # tek baslik gurultu sayilir
    return ("OLUMSUZ" if len(bad) >= 2 else "OK"), len(titles), bad[:2]
