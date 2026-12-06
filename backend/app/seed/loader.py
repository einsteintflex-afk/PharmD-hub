import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import *
from ..services.sections import SECTION_KEYS
from .catalogue import ROTATIONS, CATALOGUE
from .topics_full import TOPICS
from .drugs import DRUGS, I
from .questions import Q
from .guidelines import GUIDELINES, NEWS_SOURCES


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:150]


def level(c):
    n = sum(1 for k in SECTION_KEYS if c.get(k))
    return "complete" if n >= 24 else "partial" if n >= 3 else "outline"


def seed_all(db: Session) -> dict:
    """Idempotent: only inserts rows that do not exist. Never overwrites admin edits."""
    stats = dict(rotations=0, topics=0, drugs=0, interactions=0, questions=0, guidelines=0, sources=0)
    rots = {}
    for i, (s, name, icon, desc) in enumerate(ROTATIONS):
        r = db.scalar(select(Rotation).where(Rotation.slug == s))
        if not r:
            r = Rotation(slug=s, name=name, icon=icon, description=desc, position=i)
            db.add(r)
            db.flush()
            stats["rotations"] += 1
        rots[s] = r
    full = {(t["rotation"], t["title"]): t for t in TOPICS}
    for rs, specs in CATALOGUE.items():
        for spec, titles in specs.items():
            for title in titles:
                sl = slug(title)
                if db.scalar(select(Topic.id).where(Topic.slug == sl)):
                    continue
                f = full.get((rs, title))
                content = f["content"] if f else {}
                db.add(Topic(rotation_id=rots[rs].id, specialty=spec, slug=sl, title=title, summary=(f or {}).get("summary", ""),
                             status="published", is_premium=True, content=content, content_level=level(content)))
                stats["topics"] += 1
    db.flush()
    for t in db.scalars(select(Topic).where(Topic.content_level != "outline")):
        if not db.scalar(select(TopicVersion.id).where(TopicVersion.topic_id == t.id)):
            db.add(TopicVersion(topic_id=t.id, version=t.version, title=t.title, content=t.content))
    byslug = {}
    for d in DRUGS:
        sl = slug(d["generic_name"])
        row = db.scalar(select(Drug).where(Drug.slug == sl))
        if not row:
            row = Drug(slug=sl, **d)
            db.add(row)
            db.flush()
            stats["drugs"] += 1
        byslug[d["generic_name"]] = row
    for a, b, sev, mech, cons, mgmt, mon in I:
        da, dbb = byslug[a], byslug[b]
        x, y = sorted([da.id, dbb.id])
        if db.scalar(select(Interaction.id).where(Interaction.drug_a_id == x, Interaction.drug_b_id == y)):
            continue
        db.add(Interaction(drug_a_id=x, drug_b_id=y, severity=sev, mechanism=mech, consequence=cons, management=mgmt, monitoring=mon,
                           references=["Joint Formulary Committee. British National Formulary: Appendix 1 Interactions (current edition).",
                                       "Stockley's Drug Interactions. Pharmaceutical Press (current edition).",
                                       "Manufacturer prescribing information for each drug."], verified=False))
        stats["interactions"] += 1
    if not db.scalar(select(Question.id).limit(1)):
        for q in Q:
            db.add(Question(**q))
            stats["questions"] += 1
    for g in GUIDELINES:
        if not db.scalar(select(Guideline.id).where(Guideline.title == g["title"], Guideline.organisation == g["organisation"])):
            db.add(Guideline(**g))
            stats["guidelines"] += 1
    for name, url, cat in NEWS_SOURCES:
        if not db.scalar(select(NewsSource.id).where(NewsSource.feed_url == url)):
            db.add(NewsSource(name=name, feed_url=url, category=cat))
            stats["sources"] += 1
    db.commit()
    return stats
