from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, or_
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ..db import get_db
from ..deps import current_user, require_access
from ..models import (Drug, Interaction, Guideline, NewsItem, Topic, Question, FileAsset, Announcement, SupportTicket, User, Rotation)
from ..schemas import clean
from ..services import calculators as calc
from ..services.subscription import compute_access

router = APIRouter(prefix="/api", tags=["reference"])

# ------------------------------------------------------------------ calculators
CALC_INFO = {k: (v.__doc__ or "") for k, v in calc.REGISTRY.items()}


@router.get("/calculators")
def calculators(user: User = Depends(require_access)):
    return sorted(calc.REGISTRY.keys())


@router.post("/calculators/{name}")
def run_calc(name: str, body: dict, user: User = Depends(require_access), db: Session = Depends(get_db)):
    fn = calc.REGISTRY.get(name)
    if not fn:
        raise HTTPException(404, "Unknown calculator")
    try:
        return fn(**body)
    except calc.CalcError as e:
        raise HTTPException(422, str(e))
    except TypeError as e:
        raise HTTPException(422, "Missing or unexpected input fields")


class RenalIn(BaseModel):
    drug_slug: str
    crcl: float


@router.post("/calculators/renal-dose/lookup")
def renal_lookup(body: RenalIn, user: User = Depends(require_access), db: Session = Depends(get_db)):
    d = db.scalar(select(Drug).where(Drug.slug == body.drug_slug))
    if not d:
        raise HTTPException(404, "Drug not found")
    try:
        r = calc.renal_dose_band(body.crcl, (d.data or {}).get("renal_bands"))
    except calc.CalcError as e:
        raise HTTPException(422, str(e))
    return {**r, "drug": d.generic_name}


# ------------------------------------------------------------------ drugs and interactions
def drug_card(d: Drug):
    return {"id": d.id, "slug": d.slug, "generic_name": d.generic_name, "brand_names": d.brand_names, "therapeutic_class": d.therapeutic_class}


@router.get("/drugs")
def drugs(q: str | None = None, limit: int = 50, user: User = Depends(require_access), db: Session = Depends(get_db)):
    stmt = select(Drug).where(Drug.status == "published")
    if q:
        like = f"%{q[:60]}%"
        stmt = stmt.where(or_(Drug.generic_name.ilike(like), Drug.therapeutic_class.ilike(like), Drug.slug.ilike(like)))
    rows = db.scalars(stmt.order_by(Drug.generic_name).limit(min(limit, 200))).all()
    if q:  # brand name match (JSON column) done in Python
        extra = [d for d in db.scalars(select(Drug).where(Drug.status == "published")) if any(q.lower() in b.lower() for b in d.brand_names or [])]
        rows = list({d.id: d for d in rows + extra}.values())
    return [drug_card(d) for d in rows]


@router.get("/drugs/{slug}")
def drug(slug: str, user: User = Depends(require_access), db: Session = Depends(get_db)):
    d = db.scalar(select(Drug).where(Drug.slug == slug, Drug.status == "published"))
    if not d:
        raise HTTPException(404, "Drug not found")
    inter = db.scalars(select(Interaction).where(or_(Interaction.drug_a_id == d.id, Interaction.drug_b_id == d.id), Interaction.status == "published")).all()
    names = {x.id: x.generic_name for x in db.scalars(select(Drug).where(Drug.id.in_([i.drug_a_id for i in inter] + [i.drug_b_id for i in inter])))}
    return {**drug_card(d), "monograph": d.data, "interactions": [
        {"with": names.get(i.drug_b_id if i.drug_a_id == d.id else i.drug_a_id), "severity": i.severity} for i in inter]}


class CheckIn(BaseModel):
    drugs: list[str] = Field(min_length=2, max_length=20)  # slugs


SEV_ORDER = {"contraindicated": 0, "major": 1, "moderate": 2, "minor": 3}


@router.post("/interactions/check")
def check(body: CheckIn, user: User = Depends(require_access), db: Session = Depends(get_db)):
    ds = db.scalars(select(Drug).where(Drug.slug.in_(set(body.drugs)), Drug.status == "published")).all()
    found = {d.slug: d for d in ds}
    unknown = [s for s in set(body.drugs) if s not in found]
    ids = [d.id for d in ds]
    inter = db.scalars(select(Interaction).where(Interaction.drug_a_id.in_(ids), Interaction.drug_b_id.in_(ids), Interaction.status == "published")).all()
    byid = {d.id: d for d in ds}
    hits = [{"drug_a": byid[i.drug_a_id].generic_name, "drug_b": byid[i.drug_b_id].generic_name, "severity": i.severity,
             "mechanism": i.mechanism, "consequence": i.consequence, "management": i.management, "monitoring": i.monitoring,
             "references": i.references, "verified": i.verified} for i in inter]
    hits.sort(key=lambda h: SEV_ORDER.get(h["severity"], 9))
    pairs_with_hit = {frozenset((h["drug_a"], h["drug_b"])) for h in hits}
    names = sorted(d.generic_name for d in ds)
    unchecked = [f"{a} + {b}" for i, a in enumerate(names) for b in names[i + 1:] if frozenset((a, b)) not in pairs_with_hit]
    return {"interactions": hits, "unknown_drugs": unknown, "pairs_without_curated_record": unchecked,
            "disclaimer": "No curated record does NOT mean no interaction. This dataset is limited; always consult a full interaction "
                          "reference (e.g. BNF, Stockley's, product labelling) and apply clinical judgement."}


# ------------------------------------------------------------------ guidelines
@router.get("/guidelines")
def guidelines(q: str | None = None, organisation: str | None = None, category: str | None = None,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Guideline).where(Guideline.status == "published")
    if q:
        stmt = stmt.where(or_(Guideline.title.ilike(f"%{q[:80]}%"), Guideline.summary.ilike(f"%{q[:80]}%")))
    if organisation:
        stmt = stmt.where(Guideline.organisation == organisation)
    if category:
        stmt = stmt.where(Guideline.category == category)
    rows = db.scalars(stmt.order_by(Guideline.organisation, Guideline.title)).all()
    files = {f.guideline_id: f for f in db.scalars(select(FileAsset).where(FileAsset.kind == "guideline", FileAsset.is_current.is_(True)))}
    return [{"id": g.id, "title": g.title, "organisation": g.organisation, "category": g.category, "published_on": g.published_on,
             "version_info": g.version_info, "source_url": g.source_url, "licence_note": g.licence_note, "summary": g.summary,
             "update_history": g.update_history, "file_id": files[g.id].id if g.id in files else None} for g in rows]


@router.get("/guidelines/facets")
def guideline_facets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Guideline).where(Guideline.status == "published")).all()
    return {"organisations": sorted({g.organisation for g in rows}), "categories": sorted({g.category for g in rows})}


# ------------------------------------------------------------------ news
@router.get("/news")
def news(category: str | None = None, q: str | None = None, limit: int = 30, offset: int = 0,
         user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(NewsItem).where(NewsItem.status == "published")
    if category:
        stmt = stmt.where(NewsItem.category == category)
    if q:
        stmt = stmt.where(NewsItem.title.ilike(f"%{q[:80]}%"))
    rows = db.scalars(stmt.order_by(NewsItem.published_at.desc()).limit(min(limit, 100)).offset(offset)).all()
    return [{"id": n.id, "title": n.title, "summary": n.summary, "source_name": n.source_name, "url": n.url,
             "category": n.category, "published_at": n.published_at} for n in rows]


# ------------------------------------------------------------------ announcements / support
@router.get("/announcements")
def announcements(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": a.id, "title": a.title, "body": a.body, "level": a.level}
            for a in db.scalars(select(Announcement).where(Announcement.active.is_(True)).order_by(Announcement.created_at.desc()))]


class TicketIn(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=5, max_length=4000)


@router.post("/support", status_code=201)
def create_ticket(body: TicketIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = SupportTicket(user_id=user.id, subject=clean(body.subject), message=clean(body.message))
    db.add(t)
    db.commit()
    return {"id": t.id, "status": t.status}


@router.get("/support")
def my_tickets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": t.id, "subject": t.subject, "message": t.message, "status": t.status, "admin_reply": t.admin_reply, "created_at": t.created_at}
            for t in db.scalars(select(SupportTicket).where(SupportTicket.user_id == user.id).order_by(SupportTicket.created_at.desc()))]


# ------------------------------------------------------------------ global search
@router.get("/search")
def search(q: str, types: str | None = None, rotation: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = q.strip()[:80]
    if len(q) < 2:
        raise HTTPException(422, "Query must be at least 2 characters")
    like = f"%{q}%"
    want = set(types.split(",")) if types else None
    acc = compute_access(db, user)["has_access"]
    out: list[dict] = []

    def score(title: str) -> int:
        t = title.lower()
        return 0 if t == q.lower() else 1 if t.startswith(q.lower()) else 2

    def on(k):
        return want is None or k in want

    if on("topic"):
        stmt = select(Topic, Rotation).join(Rotation).where(Topic.status == "published", or_(Topic.title.ilike(like), Topic.summary.ilike(like), Topic.specialty.ilike(like)))
        if rotation:
            stmt = stmt.where(Rotation.slug == rotation)
        for t, r in db.execute(stmt.limit(30)):
            out.append({"type": "topic", "title": t.title, "subtitle": f"{r.name} · {t.specialty}", "url": f"/topics/{t.slug}", "locked": t.is_premium and not acc, "rank": score(t.title)})
    if on("guideline"):
        for g in db.scalars(select(Guideline).where(Guideline.status == "published", or_(Guideline.title.ilike(like), Guideline.organisation.ilike(like))).limit(15)):
            out.append({"type": "guideline", "title": g.title, "subtitle": f"{g.organisation} · {g.published_on or ''}", "url": "/guidelines?q=" + q, "locked": False, "rank": score(g.title)})
    if on("news"):
        for n in db.scalars(select(NewsItem).where(NewsItem.status == "published", NewsItem.title.ilike(like)).order_by(NewsItem.published_at.desc()).limit(10)):
            out.append({"type": "news", "title": n.title, "subtitle": n.source_name, "url": n.url, "external": True, "locked": False, "rank": 3})
    if acc:  # premium datasets are only searchable with access
        if on("drug"):
            for d in db.scalars(select(Drug).where(Drug.status == "published", or_(Drug.generic_name.ilike(like), Drug.therapeutic_class.ilike(like))).limit(15)):
                out.append({"type": "drug", "title": d.generic_name, "subtitle": d.therapeutic_class, "url": f"/drugs/{d.slug}", "locked": False, "rank": score(d.generic_name)})
        if on("interaction"):
            ds = db.scalars(select(Drug).where(Drug.generic_name.ilike(like)).limit(10)).all()
            for d in ds:
                n = len(db.scalars(select(Interaction.id).where(or_(Interaction.drug_a_id == d.id, Interaction.drug_b_id == d.id))).all())
                if n:
                    out.append({"type": "interaction", "title": f"{d.generic_name}: {n} curated interaction(s)", "subtitle": "Interaction checker", "url": f"/interactions?drug={d.slug}", "locked": False, "rank": 2})
        if on("question"):
            for qu in db.scalars(select(Question).where(Question.status == "published", or_(Question.stem.ilike(like), Question.category.ilike(like))).limit(10)):
                out.append({"type": "question", "title": qu.stem[:140], "subtitle": f"{qu.exam.upper()} · {qu.category}", "url": f"/exams/browse?exam={qu.exam}&category={qu.category}", "locked": False, "rank": 3})
        if on("pdf"):
            for f in db.scalars(select(FileAsset).where(FileAsset.kind.in_(["topic_pdf", "guideline"]), FileAsset.is_current.is_(True), FileAsset.title.ilike(like)).limit(10)):
                out.append({"type": "pdf", "title": f.title or f.original_name, "subtitle": f"PDF v{f.version}", "url": f"/api/files/{f.id}", "locked": False, "rank": 3})
    out.sort(key=lambda x: (x["rank"], x["title"]))
    return {"query": q, "results": out, "premium_hidden": not acc}
