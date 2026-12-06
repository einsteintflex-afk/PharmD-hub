"""RSS/Atom ingestion. Items are only stored with the publication date supplied by the feed."""
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from defusedxml import ElementTree as ET
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import NewsItem, NewsSource, utcnow

log = logging.getLogger("pharmd.news")
ATOM = "{http://www.w3.org/2005/Atom}"


def _parse_date(s: str | None):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        items.append({"title": (it.findtext("title") or "").strip(), "url": (it.findtext("link") or "").strip(),
                      "summary": (it.findtext("description") or "").strip(), "date": _parse_date(it.findtext("pubDate"))})
    for e in root.iter(ATOM + "entry"):
        link = e.find(ATOM + "link")
        items.append({"title": (e.findtext(ATOM + "title") or "").strip(), "url": (link.get("href") if link is not None else "") or "",
                      "summary": (e.findtext(ATOM + "summary") or "").strip(),
                      "date": _parse_date(e.findtext(ATOM + "published") or e.findtext(ATOM + "updated"))})
    return items


def _strip(s: str) -> str:
    import re
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()[:1000]


def fetch_source(db: Session, src: NewsSource, fetcher=None) -> int:
    """Returns number of new items. Items without a feed-supplied date or http(s) link are skipped (never invented)."""
    try:
        if fetcher:
            body = fetcher(src.feed_url)
        else:
            r = httpx.get(src.feed_url, timeout=20, follow_redirects=True, headers={"User-Agent": "PharmDHubNewsReader/1.0"})
            r.raise_for_status()
            body = r.content
        parsed = parse_feed(body)
    except Exception as e:  # noqa
        src.last_error = f"{type(e).__name__}: {str(e)[:200]}"
        src.last_fetched_at = utcnow()
        db.commit()
        return 0
    new = 0
    for p in parsed:
        if not p["title"] or not p["date"] or not p["url"].startswith(("http://", "https://")):
            continue
        if db.scalar(select(NewsItem.id).where(NewsItem.url == p["url"][:600])):
            continue
        db.add(NewsItem(source_id=src.id, source_name=src.name, title=p["title"][:400], summary=_strip(p["summary"]),
                        url=p["url"][:600], category=src.category, published_at=p["date"]))
        new += 1
    src.last_error = None
    src.last_fetched_at = utcnow()
    db.commit()
    return new


def refresh_all(db: Session, fetcher=None) -> dict:
    out = {}
    for s in db.scalars(select(NewsSource).where(NewsSource.enabled.is_(True))):
        out[s.name] = fetch_source(db, s, fetcher)
    return out
