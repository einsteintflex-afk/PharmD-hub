from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ..db import get_db
from ..deps import current_user, require_access
from ..models import (Rotation, Topic, FileAsset, DownloadLog, TopicProgress, Bookmark, SyncOp, User, Question,
                      ExamAttempt, Announcement, NewsItem, Guideline, utcnow)
from ..services import storage
from ..services.subscription import compute_access
from ..services.sections import SECTION_KEYS

router = APIRouter(prefix="/api", tags=["content"])


def topic_card(t: Topic) -> dict:
    return {"id": t.id, "slug": t.slug, "title": t.title, "specialty": t.specialty, "summary": t.summary,
            "content_level": t.content_level, "is_premium": t.is_premium, "version": t.version, "updated_at": t.updated_at,
            "rotation_id": t.rotation_id, "has_pdf": False}


@router.get("/rotations")
def rotations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Topic.rotation_id, func.count(Topic.id)).where(Topic.status == "published").group_by(Topic.rotation_id)).all())
    full = dict(db.execute(select(Topic.rotation_id, func.count(Topic.id)).where(Topic.status == "published", Topic.content_level == "complete").group_by(Topic.rotation_id)).all())
    done = dict(db.execute(select(Topic.rotation_id, func.count(TopicProgress.id)).join(TopicProgress, TopicProgress.topic_id == Topic.id)
                           .where(TopicProgress.user_id == user.id, TopicProgress.completed.is_(True)).group_by(Topic.rotation_id)).all())
    rows = db.scalars(select(Rotation).where(Rotation.published.is_(True)).order_by(Rotation.position)).all()
    return [{"id": r.id, "slug": r.slug, "name": r.name, "description": r.description, "icon": r.icon,
             "topic_count": counts.get(r.id, 0), "complete_topics": full.get(r.id, 0), "completed_by_me": done.get(r.id, 0)} for r in rows]


@router.get("/rotations/{slug}")
def rotation(slug: str, q: str | None = None, specialty: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.scalar(select(Rotation).where(Rotation.slug == slug, Rotation.published.is_(True)))
    if not r:
        raise HTTPException(404, "Rotation not found")
    stmt = select(Topic).where(Topic.rotation_id == r.id, Topic.status == "published")
    if specialty:
        stmt = stmt.where(Topic.specialty == specialty)
    if q:
        stmt = stmt.where(Topic.title.ilike(f"%{q[:80]}%"))
    topics = db.scalars(stmt.order_by(Topic.specialty, Topic.title)).all()
    pdf_topics = set(db.scalars(select(FileAsset.topic_id).where(FileAsset.kind == "topic_pdf", FileAsset.is_current.is_(True))).all())
    prog = {p.topic_id: p for p in db.scalars(select(TopicProgress).where(TopicProgress.user_id == user.id))}
    cards = []
    for t in topics:
        c = topic_card(t)
        c["has_pdf"] = t.id in pdf_topics or t.content_level != "outline"
        c["completed"] = bool(prog.get(t.id) and prog[t.id].completed)
        cards.append(c)
    specs = sorted({t.specialty for t in db.scalars(select(Topic).where(Topic.rotation_id == r.id, Topic.status == "published"))})
    return {"id": r.id, "slug": r.slug, "name": r.name, "description": r.description, "specialties": specs, "topics": cards}


@router.get("/topics/{slug}")
def topic(slug: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.scalar(select(Topic).where(Topic.slug == slug, Topic.status == "published"))
    if not t:
        raise HTTPException(404, "Topic not found")
    if t.is_premium and not compute_access(db, user)["has_access"]:
        acc = compute_access(db, user)
        raise HTTPException(402, detail={"code": "subscription_required", "state": acc["state"], "message": "Subscription required to read this topic."})
    p = db.scalar(select(TopicProgress).where(TopicProgress.user_id == user.id, TopicProgress.topic_id == t.id))
    if not p:
        p = TopicProgress(user_id=user.id, topic_id=t.id)
        db.add(p)
    p.last_viewed_at = utcnow()
    bm = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == "topic", Bookmark.ref_id == t.id)) is not None
    pdf = db.scalar(select(FileAsset).where(FileAsset.topic_id == t.id, FileAsset.kind == "topic_pdf", FileAsset.is_current.is_(True)).order_by(FileAsset.created_at.desc()))
    rot = db.get(Rotation, t.rotation_id)
    db.commit()
    return {**topic_card(t), "rotation": {"slug": rot.slug, "name": rot.name}, "content": t.content, "bookmarked": bm,
            "completed": p.completed, "pdf": {"id": pdf.id, "version": pdf.version, "origin": pdf.origin, "size": pdf.size} if pdf else None,
            "section_order": SECTION_KEYS}


# --------------------------------------------------------------------------- files (private)
def _send_asset(db: Session, user: User, asset: FileAsset, action: str) -> Response:
    data = storage.read_bytes(asset.storage_key)
    db.add(DownloadLog(user_id=user.id, asset_id=asset.id, action=action))
    db.commit()
    disp = "inline" if action == "preview" else "attachment"
    safe = "".join(ch for ch in asset.original_name if ch.isalnum() or ch in "._- ") or "file.pdf"
    return Response(data, media_type=asset.content_type, headers={
        "Content-Disposition": f'{disp}; filename="{safe}"', "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "X-Asset-Version": str(asset.version)})


@router.get("/files/{asset_id}")
def get_file(asset_id: str, preview: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(FileAsset, asset_id)
    if not a:
        raise HTTPException(404, "File not found")
    if a.is_premium:
        require_access(user, db)  # raises 402 if no access
    if a.topic_id:
        t = db.get(Topic, a.topic_id)
        if t and t.status != "published" and user.role != "admin":
            raise HTTPException(404, "File not found")
    if a.guideline_id:
        g = db.get(Guideline, a.guideline_id)
        if g and g.status != "published" and user.role != "admin":
            raise HTTPException(404, "File not found")
    return _send_asset(db, user, a, "preview" if preview else "download")


@router.get("/topics/{slug}/pdf")
def topic_pdf(slug: str, preview: bool = False, user: User = Depends(require_access), db: Session = Depends(get_db)):
    t = db.scalar(select(Topic).where(Topic.slug == slug, Topic.status == "published"))
    if not t:
        raise HTTPException(404, "Topic not found")
    a = db.scalar(select(FileAsset).where(FileAsset.topic_id == t.id, FileAsset.kind == "topic_pdf", FileAsset.is_current.is_(True)).order_by(FileAsset.created_at.desc()))
    if not a:
        from .admin import generate_topic_pdf
        if t.content_level == "outline":
            raise HTTPException(404, "No PDF is available yet for this topic")
        a = generate_topic_pdf(db, t, None)
    return _send_asset(db, user, a, "preview" if preview else "download")


# --------------------------------------------------------------------------- progress / bookmarks / sync
class BookmarkIn(BaseModel):
    kind: str = Field(pattern="^(topic|question)$")
    ref_id: str = Field(max_length=32)


@router.get("/bookmarks")
def bookmarks(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Bookmark).where(Bookmark.user_id == user.id).order_by(Bookmark.created_at.desc())).all()
    out = []
    for b in rows:
        if b.kind == "topic":
            t = db.get(Topic, b.ref_id)
            if t:
                out.append({"kind": "topic", "id": t.id, "title": t.title, "slug": t.slug})
        else:
            q = db.get(Question, b.ref_id)
            if q:
                out.append({"kind": "question", "id": q.id, "title": q.stem[:120], "exam": q.exam})
    return out


@router.put("/bookmarks")
def add_bookmark(body: BookmarkIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tgt = db.get(Topic if body.kind == "topic" else Question, body.ref_id)
    if not tgt:
        raise HTTPException(404, "Item not found")
    if not db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == body.kind, Bookmark.ref_id == body.ref_id)):
        db.add(Bookmark(user_id=user.id, kind=body.kind, ref_id=body.ref_id))
        db.commit()
    return {"bookmarked": True}


@router.delete("/bookmarks")
def del_bookmark(kind: str, ref_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == kind, Bookmark.ref_id == ref_id))
    if b:
        db.delete(b)
        db.commit()
    return {"bookmarked": False}


class ProgressIn(BaseModel):
    completed: bool | None = None
    sections_read: list[str] | None = None


@router.put("/topics/{slug}/progress")
def set_progress(slug: str, body: ProgressIn, user: User = Depends(require_access), db: Session = Depends(get_db)):
    t = db.scalar(select(Topic).where(Topic.slug == slug))
    if not t:
        raise HTTPException(404, "Topic not found")
    _apply_progress(db, user.id, t.id, body.completed, body.sections_read, utcnow())
    db.commit()
    return {"ok": True}


def _apply_progress(db, user_id, topic_id, completed, sections, ts):
    p = db.scalar(select(TopicProgress).where(TopicProgress.user_id == user_id, TopicProgress.topic_id == topic_id))
    if not p:
        p = TopicProgress(user_id=user_id, topic_id=topic_id, sections_read=[])
        db.add(p)
        db.flush()  # autoflush is off: make the row visible to later ops in the same batch
    if p.client_ts and ts and p.client_ts.replace(tzinfo=ts.tzinfo) > ts:
        return  # a newer change from another device already won (last-write-wins)
    if completed is not None:
        p.completed = completed
    if sections is not None:
        p.sections_read = sorted(set((p.sections_read or []) + [s for s in sections if s in SECTION_KEYS]))
    p.last_viewed_at = utcnow()
    p.client_ts = ts


class SyncOpIn(BaseModel):
    op_id: str = Field(min_length=8, max_length=64)
    type: str = Field(pattern="^(progress|bookmark_add|bookmark_remove)$")
    topic_slug: str | None = None
    kind: str | None = None
    ref_id: str | None = None
    completed: bool | None = None
    sections_read: list[str] | None = None
    client_ts: datetime


class SyncIn(BaseModel):
    ops: list[SyncOpIn] = Field(max_length=200)


@router.post("/sync")
def sync(body: SyncIn, user: User = Depends(require_access), db: Session = Depends(get_db)):
    """Apply offline-queued operations. Each op_id is applied at most once (idempotent replays)."""
    results = {}
    for op in sorted(body.ops, key=lambda o: o.client_ts):
        if db.get(SyncOp, op.op_id):
            results[op.op_id] = "duplicate"
            continue
        status = "applied"
        if op.type == "progress":
            t = db.scalar(select(Topic).where(Topic.slug == op.topic_slug))
            if not t:
                status = "not_found"
            else:
                ts = op.client_ts if op.client_ts.tzinfo else op.client_ts.replace(tzinfo=utcnow().tzinfo)
                _apply_progress(db, user.id, t.id, op.completed, op.sections_read, ts)
        elif op.type in ("bookmark_add", "bookmark_remove") and op.kind in ("topic", "question") and op.ref_id:
            ex = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == op.kind, Bookmark.ref_id == op.ref_id))
            if op.type == "bookmark_add" and not ex and db.get(Topic if op.kind == "topic" else Question, op.ref_id):
                db.add(Bookmark(user_id=user.id, kind=op.kind, ref_id=op.ref_id))
                db.flush()
            elif op.type == "bookmark_remove" and ex:
                db.delete(ex)
        else:
            status = "invalid"
        db.add(SyncOp(id=op.op_id, user_id=user.id))
        results[op.op_id] = status
    db.commit()
    return {"results": results}


# --------------------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    acc = compute_access(db, user)
    recent = db.execute(select(Topic, TopicProgress).join(TopicProgress, TopicProgress.topic_id == Topic.id)
                        .where(TopicProgress.user_id == user.id).order_by(TopicProgress.last_viewed_at.desc()).limit(6)).all()
    attempts = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user.id, ExamAttempt.submitted_at.is_not(None))
                          .order_by(ExamAttempt.submitted_at.desc()).limit(5)).all()
    studied = db.scalar(select(func.count(TopicProgress.id)).where(TopicProgress.user_id == user.id)) or 0
    completed = db.scalar(select(func.count(TopicProgress.id)).where(TopicProgress.user_id == user.id, TopicProgress.completed.is_(True))) or 0
    total_topics = db.scalar(select(func.count(Topic.id)).where(Topic.status == "published")) or 0
    all_att = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user.id, ExamAttempt.submitted_at.is_not(None))).all()
    avg = round(sum(a.score / a.max_score * 100 for a in all_att if a.max_score) / len(all_att), 1) if all_att else None
    rot_prog = rotations(user, db)
    guidelines = db.scalars(select(Guideline).where(Guideline.status == "published").order_by(Guideline.created_at.desc()).limit(4)).all()
    news = db.scalars(select(NewsItem).where(NewsItem.status == "published").order_by(NewsItem.published_at.desc()).limit(5)).all()
    ann = db.scalars(select(Announcement).where(Announcement.active.is_(True)).order_by(Announcement.created_at.desc()).limit(3)).all()
    bms = bookmarks(user, db)[:6]
    return {
        "access": acc,
        "stats": {"topics_studied": studied, "topics_completed": completed, "topics_total": total_topics,
                  "exams_taken": len(all_att), "average_score": avg},
        "rotation_progress": [{"slug": r["slug"], "name": r["name"], "completed": r["completed_by_me"], "total": r["topic_count"]} for r in rot_prog],
        "recent_topics": [{"slug": t.slug, "title": t.title, "viewed_at": p.last_viewed_at, "completed": p.completed} for t, p in recent],
        "bookmarks": bms,
        "recent_attempts": [{"id": a.id, "exam": a.exam, "score": a.score, "max_score": a.max_score, "submitted_at": a.submitted_at} for a in attempts],
        "guidelines": [{"id": g.id, "title": g.title, "organisation": g.organisation, "published_on": g.published_on, "source_url": g.source_url} for g in guidelines],
        "news": [{"id": n.id, "title": n.title, "source_name": n.source_name, "url": n.url, "published_at": n.published_at} for n in news],
        "announcements": [{"id": a.id, "title": a.title, "body": a.body, "level": a.level} for a in ann],
    }
