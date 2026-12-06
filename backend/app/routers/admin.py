import re
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, case
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import require_admin
from ..models import *
from ..schemas import clean
from ..security import new_token, sha256, normalize_email
from ..services import paystack as ps, storage
from ..services.audit import audit
from ..services.email import send_email
from ..services.news import refresh_all, fetch_source
from ..services.pdfgen import build_topic_pdf
from ..services.sections import SECTION_KEYS
from ..services.subscription import compute_access, grant_subscription

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def safe_name(n: str | None, default: str) -> str:
    base = (n or default).replace("\\", "/").split("/")[-1].lstrip(".")
    return clean(base)[:200] or default


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:150] or "item"


# ------------------------------------------------------------------ users
@router.get("/users")
def users(q: str | None = None, role: str | None = None, limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(User)
    if q:
        stmt = stmt.where(or_(User.email.ilike(f"%{q[:80]}%"), User.full_name.ilike(f"%{q[:80]}%")))
    if role:
        stmt = stmt.where(User.role == role)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(User.created_at.desc()).limit(min(limit, 200)).offset(offset)).all()
    return {"total": total, "items": [{"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "status": u.status,
                                        "email_verified": u.email_verified, "created_at": u.created_at, "last_login_at": u.last_login_at,
                                        "subscription": compute_access(db, u)} for u in rows]}


@router.get("/users/{uid_}")
def user_detail(uid_: str, db: Session = Depends(get_db)):
    u = db.get(User, uid_)
    if not u:
        raise HTTPException(404, "User not found")
    pays = db.scalars(select(Payment).where(Payment.user_id == u.id).order_by(Payment.created_at.desc())).all()
    prog = db.scalars(select(TopicProgress).where(TopicProgress.user_id == u.id)).all()
    atts = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == u.id, ExamAttempt.submitted_at.is_not(None))).all()
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "university": u.university, "role": u.role, "status": u.status,
            "suspension_reason": u.suspension_reason, "email_verified": u.email_verified, "created_at": u.created_at,
            "trial": {"started_at": u.trial_started_at, "expires_at": u.trial_expires_at, "denied_reason": u.trial_denied_reason},
            "subscription": compute_access(db, u),
            "payments": [{"reference": p.reference, "amount": p.amount, "status": p.status, "created_at": p.created_at} for p in pays],
            "progress": {"topics_studied": len(prog), "topics_completed": sum(1 for p in prog if p.completed),
                         "exams": len(atts), "avg_percent": round(sum(a.score / a.max_score * 100 for a in atts if a.max_score) / len(atts), 1) if atts else None}}


class UserPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(active|suspended)$")
    suspension_reason: str | None = Field(default=None, max_length=500)
    full_name: str | None = None


@router.patch("/users/{uid_}")
def patch_user(uid_: str, body: UserPatch, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid_)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id and body.status == "suspended":
        raise HTTPException(400, "You cannot suspend your own account")
    # Role changes are deliberately NOT possible here; admins are created only via invitation or setup.
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(u, k, clean(v) if isinstance(v, str) else v)
    if body.status == "active":
        u.suspension_reason = None
    audit(db, admin.id, "admin.user_update", "user", u.id, body.model_dump(exclude_none=True), request)
    db.commit()
    return {"ok": True}


class GrantIn(BaseModel):
    days: int = Field(default=30, ge=1, le=365)
    reason: str = Field(min_length=3, max_length=300)


@router.post("/users/{uid_}/grant-subscription")
def grant(uid_: str, body: GrantIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid_)
    if not u:
        raise HTTPException(404, "User not found")
    s = grant_subscription(db, u.id, None, source="admin_grant", days=body.days)
    audit(db, admin.id, "admin.grant_subscription", "user", u.id, {"days": body.days, "reason": body.reason}, request)
    db.commit()
    return {"ends_at": s.ends_at}


class InviteIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)


@router.post("/invitations")
def invite(body: InviteIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "A user with this e-mail already exists")
    raw = new_token()
    db.add(EmailToken(purpose="invite", email=email, token_hash=sha256(raw), expires_at=utcnow() + timedelta(days=3)))
    send_email(db, email, "Administrator invitation - PharmD Clinical Hub",
               f"You have been invited as an administrator. Accept within 3 days: {get_settings().frontend_url}/accept-invite?token={raw}")
    audit(db, admin.id, "admin.invite_sent", "user", None, {"email": email}, request)
    db.commit()
    return {"ok": True}


@router.get("/outbox")
def outbox(db: Session = Depends(get_db)):
    if get_settings().is_prod:
        raise HTTPException(404)
    return [{"to": o.to, "subject": o.subject, "body": o.body} for o in db.scalars(select(Outbox).order_by(Outbox.id.desc()).limit(30))]


# ------------------------------------------------------------------ payments
@router.get("/payments")
def payments(status: str | None = None, q: str | None = None, limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(Payment, User.email).join(User)
    if status:
        stmt = stmt.where(Payment.status == status)
    if q:
        stmt = stmt.where(or_(Payment.reference.ilike(f"%{q[:60]}%"), User.email.ilike(f"%{q[:60]}%")))
    rows = db.execute(stmt.order_by(Payment.created_at.desc()).limit(min(limit, 200)).offset(offset)).all()
    return [{"reference": p.reference, "email": e, "amount": p.amount, "currency": p.currency, "status": p.status, "mode": p.mode,
             "created_at": p.created_at, "paid_at": p.paid_at, "gateway_response": p.gateway_response, "channel": p.channel} for p, e in rows]


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    now = utcnow()
    cnt = lambda *w: db.scalar(select(func.count(Payment.id)).where(*w)) or 0
    revenue = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "success")) or 0
    active_subs = db.scalar(select(func.count(func.distinct(Subscription.user_id))).where(Subscription.starts_at <= now, Subscription.ends_at > now)) or 0
    ever = db.scalar(select(func.count(func.distinct(Subscription.user_id)))) or 0
    trial_users = db.scalar(select(func.count(User.id)).where(User.trial_expires_at > now, User.role == "student")) or 0
    students = db.scalar(select(func.count(User.id)).where(User.role == "student")) or 0
    return {"payments": {"total": cnt(), "successful": cnt(Payment.status == "success"), "failed": cnt(Payment.status.in_(["failed", "abandoned"])),
                         "pending": cnt(Payment.status == "pending"), "flagged": cnt(Payment.status == "flagged")},
            "revenue_pesewas": int(revenue), "revenue_display": f"GH₵{revenue / 100:,.2f}",
            "active_subscribers": active_subs, "expired_subscriptions": max(0, ever - active_subs), "trial_users": trial_users,
            "students": students, "topics_published": db.scalar(select(func.count(Topic.id)).where(Topic.status == "published")),
            "questions": db.scalar(select(func.count(Question.id))), "downloads": db.scalar(select(func.count(DownloadLog.id))),
            "exam_attempts": db.scalar(select(func.count(ExamAttempt.id)).where(ExamAttempt.submitted_at.is_not(None)))}


@router.get("/paystack/status")
def paystack_status(live_check: bool = False):
    s = get_settings()
    k = s.paystack_secret_key
    out = {"mode": s.paystack_mode, "environment": s.env, "secret_key_configured": bool(k),
           "secret_key_prefix_ok": bool(k) and k.startswith("sk_live_" if s.paystack_mode == "live" else "sk_test_"),
           "public_key_configured": bool(s.paystack_public_key), "base_url": s.paystack_base_url,
           "webhook_secret": "separate" if s.paystack_webhook_secret else "uses secret key (Paystack default)",
           "webhook_url": f"{s.api_public_url}/api/paystack/webhook", "callback_url": f"{s.api_public_url}/api/payments/callback",
           "currency": s.currency, "price_pesewas": s.subscription_price_pesewas, "config_problems": s.validate(),
           "live_payments_verified": False,
           "note": "Live payments are NOT considered working until a real live-mode transaction has been completed and verified end-to-end."}
    if live_check:
        try:
            ps.get_paystack().ping()
            out["connectivity"] = "ok"
        except ps.PaystackError as e:
            out["connectivity"] = f"failed: {e}"
    return out


@router.post("/payments/reconcile")
def reconcile(db: Session = Depends(get_db)):
    return {"reverified": ps.reconcile_pending(db, older_than_minutes=0)}


# ------------------------------------------------------------------ rotations / topics
class RotationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = None
    description: str = ""
    icon: str = "stethoscope"
    position: int = 0
    published: bool = True


@router.get("/rotations")
def a_rotations(db: Session = Depends(get_db)):
    return [{"id": r.id, "slug": r.slug, "name": r.name, "description": r.description, "icon": r.icon, "position": r.position, "published": r.published}
            for r in db.scalars(select(Rotation).order_by(Rotation.position))]


@router.post("/rotations", status_code=201)
def a_rot_create(body: RotationIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    slug = slugify(body.slug or body.name)
    if db.scalar(select(Rotation).where(Rotation.slug == slug)):
        raise HTTPException(409, "Slug already exists")
    r = Rotation(slug=slug, **body.model_dump(exclude={"slug"}))
    db.add(r)
    db.flush()
    audit(db, admin.id, "rotation.create", "rotation", r.id, {"name": r.name}, request)
    db.commit()
    return {"id": r.id, "slug": r.slug}


@router.put("/rotations/{rid}")
def a_rot_update(rid: str, body: RotationIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(Rotation, rid)
    if not r:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude={"slug"}).items():
        setattr(r, k, v)
    audit(db, admin.id, "rotation.update", "rotation", r.id, None, request)
    db.commit()
    return {"ok": True}


class TopicIn(BaseModel):
    rotation_id: str
    specialty: str = Field(min_length=2, max_length=100)
    title: str = Field(min_length=2, max_length=250)
    summary: str = Field(default="", max_length=3000)
    slug: str | None = None
    is_premium: bool = True
    content: dict = {}


def _level(content: dict) -> str:
    n = sum(1 for k in SECTION_KEYS if content.get(k))
    return "complete" if n >= 24 else "partial" if n >= 3 else "outline"


def _validate_content(content: dict):
    bad = [k for k in content if k not in SECTION_KEYS and k != "algorithms"]
    if bad:
        raise HTTPException(422, f"Unknown content sections: {', '.join(bad)}")
    for a in content.get("algorithms", []) or []:
        if not isinstance(a, dict) or not isinstance(a.get("nodes"), list) or not all(isinstance(n, dict) and n.get("text") for n in a["nodes"]):
            raise HTTPException(422, "Each algorithm needs a title and nodes with text")


@router.get("/topics")
def a_topics(rotation_id: str | None = None, status: str | None = None, q: str | None = None, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(Topic)
    if rotation_id:
        stmt = stmt.where(Topic.rotation_id == rotation_id)
    if status:
        stmt = stmt.where(Topic.status == status)
    if q:
        stmt = stmt.where(Topic.title.ilike(f"%{q[:80]}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Topic.title).limit(min(limit, 300)).offset(offset)).all()
    return {"total": total, "items": [{"id": t.id, "slug": t.slug, "title": t.title, "specialty": t.specialty, "status": t.status,
                                       "content_level": t.content_level, "version": t.version, "rotation_id": t.rotation_id} for t in rows]}


@router.get("/topics/{tid}")
def a_topic(tid: str, db: Session = Depends(get_db)):
    t = db.get(Topic, tid)
    if not t:
        raise HTTPException(404)
    return {"id": t.id, "slug": t.slug, "rotation_id": t.rotation_id, "specialty": t.specialty, "title": t.title, "summary": t.summary,
            "status": t.status, "is_premium": t.is_premium, "content": t.content, "version": t.version, "content_level": t.content_level}


@router.post("/topics", status_code=201)
def a_topic_create(body: TopicIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.get(Rotation, body.rotation_id):
        raise HTTPException(422, "Unknown rotation")
    _validate_content(body.content)
    slug = slugify(body.slug or body.title)
    base, n = slug, 2
    while db.scalar(select(Topic.id).where(Topic.slug == slug)):
        slug, n = f"{base}-{n}", n + 1
    t = Topic(rotation_id=body.rotation_id, specialty=clean(body.specialty), title=clean(body.title), summary=clean(body.summary), slug=slug,
              is_premium=body.is_premium, content=body.content, content_level=_level(body.content), status="draft")
    db.add(t)
    db.flush()
    db.add(TopicVersion(topic_id=t.id, version=1, title=t.title, content=t.content, edited_by=admin.id))
    audit(db, admin.id, "topic.create", "topic", t.id, {"title": t.title}, request)
    db.commit()
    return {"id": t.id, "slug": t.slug, "version": 1}


@router.put("/topics/{tid}")
def a_topic_update(tid: str, body: TopicIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(Topic, tid)
    if not t:
        raise HTTPException(404)
    _validate_content(body.content)
    changed = body.content != t.content or clean(body.title) != t.title
    t.specialty, t.title, t.summary, t.is_premium = clean(body.specialty), clean(body.title), clean(body.summary), body.is_premium
    t.rotation_id = body.rotation_id
    if changed:
        t.version += 1
        t.content = body.content
        t.content_level = _level(body.content)
        db.add(TopicVersion(topic_id=t.id, version=t.version, title=t.title, content=t.content, edited_by=admin.id))
    audit(db, admin.id, "topic.update", "topic", t.id, {"version": t.version}, request)
    db.commit()
    return {"id": t.id, "version": t.version}


@router.get("/topics/{tid}/versions")
def a_topic_versions(tid: str, db: Session = Depends(get_db)):
    return [{"version": v.version, "title": v.title, "edited_by": v.edited_by, "created_at": v.created_at}
            for v in db.scalars(select(TopicVersion).where(TopicVersion.topic_id == tid).order_by(TopicVersion.version.desc()))]


@router.post("/topics/{tid}/restore/{version}")
def a_topic_restore(tid: str, version: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(Topic, tid)
    v = db.scalar(select(TopicVersion).where(TopicVersion.topic_id == tid, TopicVersion.version == version))
    if not t or not v:
        raise HTTPException(404)
    t.version += 1
    t.title, t.content, t.content_level = v.title, v.content, _level(v.content)
    db.add(TopicVersion(topic_id=t.id, version=t.version, title=t.title, content=t.content, edited_by=admin.id))
    audit(db, admin.id, "topic.restore", "topic", t.id, {"from": version, "to": t.version}, request)
    db.commit()
    return {"version": t.version}


@router.post("/topics/{tid}/publish")
def a_publish(request: Request, tid: str, publish: bool = True, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(Topic, tid)
    if not t:
        raise HTTPException(404)
    t.status = "published" if publish else "draft"
    t.published_at = utcnow() if publish else t.published_at
    audit(db, admin.id, "topic.publish" if publish else "topic.unpublish", "topic", t.id, None, request)
    db.commit()
    return {"status": t.status}


def generate_topic_pdf(db: Session, t: Topic, admin_id: str | None) -> FileAsset:
    rot = db.get(Rotation, t.rotation_id)
    data = build_topic_pdf({"title": t.title, "summary": t.summary, "specialty": t.specialty, "content": t.content}, t.version, rot.name)
    for old in db.scalars(select(FileAsset).where(FileAsset.topic_id == t.id, FileAsset.kind == "topic_pdf", FileAsset.is_current.is_(True))):
        old.is_current = False
    ver = (db.scalar(select(func.max(FileAsset.version)).where(FileAsset.topic_id == t.id, FileAsset.kind == "topic_pdf")) or 0) + 1
    key, h = storage.save_bytes(data, ".pdf")
    a = FileAsset(kind="topic_pdf", topic_id=t.id, origin="generated", version=ver, title=t.title, original_name=f"{t.slug}-v{t.version}.pdf",
                  storage_key=key, content_type="application/pdf", size=len(data), sha256=h, uploaded_by=admin_id)
    db.add(a)
    db.commit()
    return a


@router.post("/topics/{tid}/generate-pdf")
def a_gen_pdf(tid: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(Topic, tid)
    if not t:
        raise HTTPException(404)
    a = generate_topic_pdf(db, t, admin.id)
    audit(db, admin.id, "pdf.generate", "file", a.id, {"topic": t.slug}, request)
    db.commit()
    return {"id": a.id, "version": a.version, "size": a.size}


@router.post("/topics/{tid}/upload-pdf", status_code=201)
async def a_upload_pdf(tid: str, request: Request, file: UploadFile = File(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(Topic, tid)
    if not t:
        raise HTTPException(404)
    data, ct = await storage.read_upload(file, ("pdf",))
    for old in db.scalars(select(FileAsset).where(FileAsset.topic_id == t.id, FileAsset.kind == "topic_pdf", FileAsset.is_current.is_(True))):
        old.is_current = False
    ver = (db.scalar(select(func.max(FileAsset.version)).where(FileAsset.topic_id == t.id, FileAsset.kind == "topic_pdf")) or 0) + 1
    key, h = storage.save_bytes(data, ".pdf")
    a = FileAsset(kind="topic_pdf", topic_id=t.id, origin="uploaded", version=ver, title=t.title, original_name=safe_name(file.filename, "notes.pdf"),
                  storage_key=key, content_type=ct, size=len(data), sha256=h, uploaded_by=admin.id)
    db.add(a)
    audit(db, admin.id, "pdf.upload", "topic", t.id, {"version": ver}, request)
    db.commit()
    return {"id": a.id, "version": ver}


@router.get("/topics/{tid}/files")
def a_files(tid: str, db: Session = Depends(get_db)):
    return [{"id": f.id, "kind": f.kind, "origin": f.origin, "version": f.version, "current": f.is_current, "size": f.size, "created_at": f.created_at,
             "downloads": db.scalar(select(func.count(DownloadLog.id)).where(DownloadLog.asset_id == f.id))}
            for f in db.scalars(select(FileAsset).where(FileAsset.topic_id == tid).order_by(FileAsset.created_at.desc()))]


@router.post("/images", status_code=201)
async def a_upload_image(request: Request, file: UploadFile = File(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    data, ct = await storage.read_upload(file, ("image",))
    key, h = storage.save_bytes(data, ".img")
    a = FileAsset(kind="image", original_name=safe_name(file.filename, "image"), storage_key=key, content_type=ct, size=len(data), sha256=h,
                  uploaded_by=admin.id, title=clean(file.filename or "image")[:200])
    db.add(a)
    audit(db, admin.id, "image.upload", "file", None, None, request)
    db.commit()
    return {"id": a.id, "url": f"/api/files/{a.id}"}


# ------------------------------------------------------------------ questions
class QuestionIn(BaseModel):
    exam: str = Field(pattern="^(pasco|gppqe)$")
    qtype: str = Field(default="mcq", pattern="^(mcq|structured|case)$")
    stem: str = Field(min_length=5, max_length=6000)
    options: list[str] = []
    correct: list[int] = []
    explanation: str = ""
    model_answer: str = ""
    marking_points: list[str] = []
    category: str = Field(min_length=2, max_length=100)
    rotation_slug: str | None = None
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    year: int | None = Field(default=None, ge=1990, le=2100)
    source: str = "Original practice question"
    is_original: bool = True
    status: str = Field(default="published", pattern="^(published|draft)$")
    references: list[str] = []


def _check_q(b: QuestionIn):
    if b.qtype == "mcq":
        if len(b.options) < 2 or not b.correct or any(i < 0 or i >= len(b.options) for i in b.correct):
            raise HTTPException(422, "MCQ needs at least 2 options and valid correct answer indices")
        if not b.explanation.strip():
            raise HTTPException(422, "MCQs require an explanation")
    elif not b.marking_points:
        raise HTTPException(422, "Structured/case questions need marking points")
    if not b.is_original and not b.year:
        raise HTTPException(422, "Past-paper questions need the examination year")


@router.get("/questions")
def a_questions(exam: str | None = None, q: str | None = None, limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(Question)
    if exam:
        stmt = stmt.where(Question.exam == exam)
    if q:
        stmt = stmt.where(Question.stem.ilike(f"%{q[:80]}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Question.created_at.desc()).limit(min(limit, 200)).offset(offset)).all()
    return {"total": total, "items": [{c.name: getattr(x, c.name) for c in Question.__table__.columns} for x in rows]}


@router.post("/questions", status_code=201)
def a_q_create(body: QuestionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    _check_q(body)
    q = Question(**{**body.model_dump(), "stem": clean(body.stem)})
    db.add(q)
    db.flush()
    audit(db, admin.id, "question.create", "question", q.id, None, request)
    db.commit()
    return {"id": q.id}


@router.put("/questions/{qid}")
def a_q_update(qid: str, body: QuestionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404)
    _check_q(body)
    for k, v in body.model_dump().items():
        setattr(q, k, v)
    audit(db, admin.id, "question.update", "question", q.id, None, request)
    db.commit()
    return {"ok": True}


@router.delete("/questions/{qid}")
def a_q_delete(qid: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if q:
        q.status = "draft"  # soft-delete keeps historical attempts intact
        audit(db, admin.id, "question.unpublish", "question", qid, None, request)
        db.commit()
    return {"ok": True}


class BulkQ(BaseModel):
    questions: list[QuestionIn] = Field(max_length=500)


@router.post("/questions/import")
def a_q_import(body: BulkQ, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Import authorised past-paper material supplied by the administrator (JSON)."""
    for q in body.questions:
        _check_q(q)
    for q in body.questions:
        db.add(Question(**q.model_dump()))
    audit(db, admin.id, "question.import", "question", None, {"count": len(body.questions)}, request)
    db.commit()
    return {"imported": len(body.questions)}


# ------------------------------------------------------------------ drugs / interactions
class DrugIn(BaseModel):
    generic_name: str = Field(min_length=2, max_length=200)
    brand_names: list[str] = []
    therapeutic_class: str = ""
    data: dict = {}
    status: str = Field(default="published", pattern="^(published|draft)$")


@router.get("/drugs")
def a_drugs(db: Session = Depends(get_db)):
    return [{"id": d.id, "slug": d.slug, "generic_name": d.generic_name, "therapeutic_class": d.therapeutic_class, "status": d.status}
            for d in db.scalars(select(Drug).order_by(Drug.generic_name))]


@router.get("/drugs/{did}")
def a_drug(did: str, db: Session = Depends(get_db)):
    d = db.get(Drug, did)
    if not d:
        raise HTTPException(404)
    return {"id": d.id, "slug": d.slug, "generic_name": d.generic_name, "brand_names": d.brand_names, "therapeutic_class": d.therapeutic_class, "data": d.data, "status": d.status}


@router.post("/drugs", status_code=201)
def a_drug_create(body: DrugIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    slug = slugify(body.generic_name)
    if db.scalar(select(Drug).where(or_(Drug.slug == slug, Drug.generic_name == body.generic_name))):
        raise HTTPException(409, "Drug already exists")
    d = Drug(slug=slug, **body.model_dump())
    db.add(d)
    db.flush()
    audit(db, admin.id, "drug.create", "drug", d.id, None, request)
    db.commit()
    return {"id": d.id, "slug": slug}


@router.put("/drugs/{did}")
def a_drug_update(did: str, body: DrugIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(Drug, did)
    if not d:
        raise HTTPException(404)
    for k, v in body.model_dump().items():
        setattr(d, k, v)
    audit(db, admin.id, "drug.update", "drug", d.id, None, request)
    db.commit()
    return {"ok": True}


class InteractionIn(BaseModel):
    drug_a: str  # slug
    drug_b: str
    severity: str = Field(pattern="^(contraindicated|major|moderate|minor)$")
    mechanism: str = ""
    consequence: str = ""
    management: str = ""
    monitoring: str = ""
    references: list[str] = Field(min_length=1)
    verified: bool = False
    status: str = Field(default="published", pattern="^(published|draft)$")


@router.get("/interactions")
def a_interactions(db: Session = Depends(get_db)):
    names = {d.id: d.generic_name for d in db.scalars(select(Drug))}
    return [{"id": i.id, "drug_a": names.get(i.drug_a_id), "drug_b": names.get(i.drug_b_id), "severity": i.severity, "verified": i.verified, "status": i.status}
            for i in db.scalars(select(Interaction))]


@router.post("/interactions", status_code=201)
def a_int_create(body: InteractionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.scalar(select(Drug).where(Drug.slug == body.drug_a))
    b = db.scalar(select(Drug).where(Drug.slug == body.drug_b))
    if not a or not b or a.id == b.id:
        raise HTTPException(422, "Two different existing drugs are required")
    a_id, b_id = sorted([a.id, b.id])
    if db.scalar(select(Interaction.id).where(Interaction.drug_a_id == a_id, Interaction.drug_b_id == b_id)):
        raise HTTPException(409, "Interaction already recorded")
    i = Interaction(drug_a_id=a_id, drug_b_id=b_id, **body.model_dump(exclude={"drug_a", "drug_b"}))
    db.add(i)
    db.flush()
    audit(db, admin.id, "interaction.create", "interaction", i.id, None, request)
    db.commit()
    return {"id": i.id}


@router.delete("/interactions/{iid}")
def a_int_delete(iid: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    i = db.get(Interaction, iid)
    if i:
        db.delete(i)
        audit(db, admin.id, "interaction.delete", "interaction", iid, None, request)
        db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ guidelines / news / announcements
class GuidelineIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    organisation: str = Field(min_length=2, max_length=100)
    category: str = Field(min_length=2, max_length=100)
    published_on: str | None = Field(default=None, max_length=20)
    version_info: str = ""
    source_url: str = Field(default="", pattern=r"^(https?://.*)?$", max_length=500)
    licence_note: str = "Link only; document not reproduced."
    summary: str = ""
    update_history: list[dict] = []
    status: str = Field(default="published", pattern="^(published|draft)$")


@router.post("/guidelines", status_code=201)
def a_g_create(body: GuidelineIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    g = Guideline(**body.model_dump())
    db.add(g)
    db.flush()
    audit(db, admin.id, "guideline.create", "guideline", g.id, None, request)
    db.commit()
    return {"id": g.id}


@router.put("/guidelines/{gid}")
def a_g_update(gid: str, body: GuidelineIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    g = db.get(Guideline, gid)
    if not g:
        raise HTTPException(404)
    old = (g.version_info, g.published_on)
    for k, v in body.model_dump().items():
        setattr(g, k, v)
    if old != (g.version_info, g.published_on):
        g.update_history = (g.update_history or []) + [{"at": utcnow().isoformat(), "version": g.version_info, "published_on": g.published_on, "by": admin.id}]
    audit(db, admin.id, "guideline.update", "guideline", g.id, None, request)
    db.commit()
    return {"ok": True}


@router.post("/guidelines/{gid}/upload", status_code=201)
async def a_g_upload(gid: str, request: Request, licence_confirmed: bool = Form(...), file: UploadFile = File(...),
                     admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    g = db.get(Guideline, gid)
    if not g:
        raise HTTPException(404)
    if not licence_confirmed:
        raise HTTPException(422, "You must confirm that you hold the right to distribute this document")
    data, ct = await storage.read_upload(file, ("pdf",))
    for old in db.scalars(select(FileAsset).where(FileAsset.guideline_id == gid, FileAsset.is_current.is_(True))):
        old.is_current = False
    ver = (db.scalar(select(func.max(FileAsset.version)).where(FileAsset.guideline_id == gid)) or 0) + 1
    key, h = storage.save_bytes(data, ".pdf")
    a = FileAsset(kind="guideline", guideline_id=gid, version=ver, title=g.title, original_name=safe_name(file.filename, "guideline.pdf"),
                  storage_key=key, content_type=ct, size=len(data), sha256=h, uploaded_by=admin.id)
    db.add(a)
    audit(db, admin.id, "guideline.upload", "guideline", gid, {"version": ver}, request)
    db.commit()
    return {"id": a.id, "version": ver}


class NewsIn(BaseModel):
    title: str = Field(min_length=3, max_length=400)
    summary: str = ""
    url: str = Field(pattern=r"^https?://", max_length=600)
    source_name: str = Field(min_length=2, max_length=100)
    category: str = "public-health"
    published_at: datetime


@router.post("/news", status_code=201)
def a_news_create(body: NewsIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(NewsItem.id).where(NewsItem.url == body.url)):
        raise HTTPException(409, "This article is already published")
    n = NewsItem(**{**body.model_dump(), "title": clean(body.title), "summary": clean(body.summary)}, manual=True)
    db.add(n)
    db.flush()
    audit(db, admin.id, "news.create", "news", n.id, None, request)
    db.commit()
    return {"id": n.id}


@router.delete("/news/{nid}")
def a_news_delete(nid: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    n = db.get(NewsItem, nid)
    if n:
        n.status = "hidden"
        audit(db, admin.id, "news.hide", "news", nid, None, request)
        db.commit()
    return {"ok": True}


class SourceIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    feed_url: str = Field(pattern=r"^https://", max_length=500)
    category: str = "public-health"
    enabled: bool = True


@router.get("/news/sources")
def a_sources(db: Session = Depends(get_db)):
    return [{"id": s.id, "name": s.name, "feed_url": s.feed_url, "category": s.category, "enabled": s.enabled,
             "last_fetched_at": s.last_fetched_at, "last_error": s.last_error} for s in db.scalars(select(NewsSource))]


@router.post("/news/sources", status_code=201)
def a_source_create(body: SourceIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(NewsSource.id).where(NewsSource.feed_url == body.feed_url)):
        raise HTTPException(409, "Feed already configured")
    s = NewsSource(**body.model_dump())
    db.add(s)
    db.flush()
    audit(db, admin.id, "news.source_create", "news_source", s.id, None, request)
    db.commit()
    return {"id": s.id}


@router.post("/news/refresh")
def a_news_refresh(db: Session = Depends(get_db)):
    return refresh_all(db)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=2000)
    level: str = Field(default="info", pattern="^(info|warning|success)$")
    active: bool = True


@router.get("/announcements")
def a_ann(db: Session = Depends(get_db)):
    return [{"id": a.id, "title": a.title, "body": a.body, "level": a.level, "active": a.active, "created_at": a.created_at}
            for a in db.scalars(select(Announcement).order_by(Announcement.created_at.desc()))]


@router.post("/announcements", status_code=201)
def a_ann_create(body: AnnouncementIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = Announcement(title=clean(body.title), body=clean(body.body), level=body.level, active=body.active)
    db.add(a)
    db.flush()
    audit(db, admin.id, "announcement.create", "announcement", a.id, None, request)
    db.commit()
    return {"id": a.id}


@router.put("/announcements/{aid}")
def a_ann_update(aid: str, body: AnnouncementIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.get(Announcement, aid)
    if not a:
        raise HTTPException(404)
    a.title, a.body, a.level, a.active = clean(body.title), clean(body.body), body.level, body.active
    audit(db, admin.id, "announcement.update", "announcement", aid, None, request)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ support, analytics, audit
@router.get("/support")
def a_support(db: Session = Depends(get_db)):
    return [{"id": t.id, "user_id": t.user_id, "subject": t.subject, "message": t.message, "status": t.status, "admin_reply": t.admin_reply, "created_at": t.created_at}
            for t in db.scalars(select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(100))]


class ReplyIn(BaseModel):
    reply: str = Field(min_length=1, max_length=4000)


@router.post("/support/{tid}/reply")
def a_support_reply(tid: str, body: ReplyIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(SupportTicket, tid)
    if not t:
        raise HTTPException(404)
    t.admin_reply, t.status = clean(body.reply), "answered"
    audit(db, admin.id, "support.reply", "ticket", tid, None, request)
    db.commit()
    return {"ok": True}


@router.get("/audit-logs")
def a_audit(action: str | None = None, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"{action[:50]}%"))
    return [{"id": a.id, "actor_id": a.actor_id, "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "meta": a.meta, "ip": a.ip, "created_at": a.created_at}
            for a in db.scalars(stmt.order_by(AuditLog.id.desc()).limit(min(limit, 500)).offset(offset))]


@router.get("/analytics")
def a_analytics(db: Session = Depends(get_db)):
    top = db.execute(select(Topic.title, func.count(TopicProgress.id)).join(TopicProgress, TopicProgress.topic_id == Topic.id)
                     .group_by(Topic.title).order_by(func.count(TopicProgress.id).desc()).limit(10)).all()
    dl = db.execute(select(FileAsset.title, func.count(DownloadLog.id)).join(DownloadLog, DownloadLog.asset_id == FileAsset.id)
                    .group_by(FileAsset.title).order_by(func.count(DownloadLog.id).desc()).limit(10)).all()
    atts = db.scalars(select(ExamAttempt).where(ExamAttempt.submitted_at.is_not(None))).all()
    cats: dict[str, list[float]] = {}
    for a in atts:
        for k, v in (a.breakdown or {}).items():
            c = cats.setdefault(k, [0, 0])
            c[0] += v["score"]
            c[1] += v["max"]
    return {"top_topics": [{"title": t, "views": n} for t, n in top], "top_downloads": [{"title": t, "downloads": n} for t, n in dl],
            "exam_attempts": len(atts), "avg_percent": round(sum(a.score / a.max_score * 100 for a in atts if a.max_score) / len(atts), 1) if atts else None,
            "category_accuracy": sorted(({"category": k, "percent": round(v[0] / v[1] * 100, 1), "answered": v[1]} for k, v in cats.items() if v[1]), key=lambda x: x["percent"])}


@router.get("/progress")
def a_progress(limit: int = 100, db: Session = Depends(get_db)):
    rows = db.execute(select(User.id, User.email, User.full_name, func.count(TopicProgress.id), func.sum(case((TopicProgress.completed.is_(True), 1), else_=0)))
                      .outerjoin(TopicProgress, TopicProgress.user_id == User.id).where(User.role == "student").group_by(User.id).limit(min(limit, 500))).all()
    return [{"user_id": i, "email": e, "full_name": n, "topics_studied": s or 0, "topics_completed": int(c or 0)} for i, e, n, s, c in rows]
