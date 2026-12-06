import random
from datetime import timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_access
from ..models import Question, ExamAttempt, Bookmark, User, utcnow

router = APIRouter(prefix="/api/exams", tags=["exams"])
GRACE_S = 10


def q_public(q: Question, order: list[int] | None = None) -> dict:
    opts = q.options or []
    shown = [opts[i] for i in order] if order else opts
    return {"id": q.id, "exam": q.exam, "qtype": q.qtype, "stem": q.stem, "options": shown, "multi": len(q.correct or []) > 1,
            "category": q.category, "rotation_slug": q.rotation_slug, "difficulty": q.difficulty, "year": q.year,
            "source": q.source, "is_original": q.is_original}


def q_full(q: Question) -> dict:
    return {**q_public(q), "correct": q.correct, "explanation": q.explanation, "model_answer": q.model_answer,
            "marking_points": q.marking_points, "references": q.references}


@router.get("/filters")
def filters(exam: str | None = None, user: User = Depends(require_access), db: Session = Depends(get_db)):
    stmt = select(Question).where(Question.status == "published")
    if exam:
        stmt = stmt.where(Question.exam == exam)
    qs = db.scalars(stmt).all()
    return {"categories": sorted({q.category for q in qs}), "years": sorted({q.year for q in qs if q.year}, reverse=True),
            "difficulties": ["easy", "medium", "hard"], "count": len(qs),
            "rotations": sorted({q.rotation_slug for q in qs if q.rotation_slug})}


@router.get("/questions")
def browse(exam: str | None = None, category: str | None = None, difficulty: str | None = None, year: int | None = None,
           rotation: str | None = None, qtype: str | None = None, bookmarked: bool = False, limit: int = 50, offset: int = 0,
           user: User = Depends(require_access), db: Session = Depends(get_db)):
    stmt = select(Question).where(Question.status == "published")
    for col, v in ((Question.exam, exam), (Question.category, category), (Question.difficulty, difficulty), (Question.year, year),
                   (Question.rotation_slug, rotation), (Question.qtype, qtype)):
        if v is not None:
            stmt = stmt.where(col == v)
    if bookmarked:
        stmt = stmt.where(Question.id.in_(select(Bookmark.ref_id).where(Bookmark.user_id == user.id, Bookmark.kind == "question")))
    qs = db.scalars(stmt.order_by(Question.year.desc().nullslast(), Question.created_at).limit(min(limit, 100)).offset(offset)).all()
    return [q_public(q) for q in qs]  # answers are never included in browse results


@router.post("/questions/{qid}/check")
def check_one(qid: str, body: dict, user: User = Depends(require_access), db: Session = Depends(get_db)):
    """Practice mode: reveal answer and explanation for a single question."""
    q = db.get(Question, qid)
    if not q or q.status != "published":
        raise HTTPException(404, "Question not found")
    sel = sorted(int(i) for i in body.get("answer", []) if isinstance(i, int))
    return {**q_full(q), "is_correct": sel == sorted(q.correct) if q.qtype == "mcq" else None}


class StartIn(BaseModel):
    exam: str = Field(pattern="^(pasco|gppqe)$")
    count: int = Field(default=20, ge=1, le=200)
    mode: str = Field(default="timed", pattern="^(timed|practice)$")
    time_limit_minutes: int | None = Field(default=None, ge=1, le=300)
    category: str | None = None
    rotation: str | None = None
    difficulty: str | None = None
    year: int | None = None
    bookmarked_only: bool = False
    qtypes: list[str] | None = None


@router.post("/start")
def start(body: StartIn, user: User = Depends(require_access), db: Session = Depends(get_db)):
    stmt = select(Question).where(Question.status == "published", Question.exam == body.exam)
    for col, v in ((Question.category, body.category), (Question.rotation_slug, body.rotation),
                   (Question.difficulty, body.difficulty), (Question.year, body.year)):
        if v is not None:
            stmt = stmt.where(col == v)
    if body.qtypes:
        stmt = stmt.where(Question.qtype.in_(body.qtypes))
    if body.bookmarked_only:
        stmt = stmt.where(Question.id.in_(select(Bookmark.ref_id).where(Bookmark.user_id == user.id, Bookmark.kind == "question")))
    pool = db.scalars(stmt).all()
    if not pool:
        raise HTTPException(404, "No questions match these filters")
    rng = random.SystemRandom()
    chosen = rng.sample(pool, min(body.count, len(pool)))
    orders = {}
    for q in chosen:
        o = list(range(len(q.options or [])))
        rng.shuffle(o)
        orders[q.id] = o
    limit_s = (body.time_limit_minutes * 60) if body.mode == "timed" and body.time_limit_minutes else (
        len(chosen) * 90 if body.mode == "timed" else None)
    att = ExamAttempt(user_id=user.id, exam=body.exam, mode=body.mode, question_ids=[q.id for q in chosen], option_orders=orders,
                      time_limit_s=limit_s, config=body.model_dump(exclude_none=True))
    db.add(att)
    db.commit()
    return _attempt_view(db, att, chosen)


def _aware(d):
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _remaining(att):
    if att.time_limit_s is None:
        return None
    return int((_aware(att.started_at) + timedelta(seconds=att.time_limit_s) - utcnow()).total_seconds())


def _attempt_view(db, att, qs=None):
    qs = qs or [db.get(Question, i) for i in att.question_ids]
    byid = {q.id: q for q in qs}
    submitted = att.submitted_at is not None
    out = {"id": att.id, "exam": att.exam, "mode": att.mode, "started_at": att.started_at, "time_limit_s": att.time_limit_s,
           "seconds_remaining": None if submitted else _remaining(att), "submitted": submitted, "expired": att.expired,
           "answers": att.answers, "score": att.score, "max_score": att.max_score, "breakdown": att.breakdown}
    if submitted:
        out["questions"] = [{**q_full(byid[i]), "options": [byid[i].options[j] for j in att.option_orders.get(i, range(len(byid[i].options)))],
                             "shown_order": att.option_orders.get(i), "your_answer": att.answers.get(i)} for i in att.question_ids if i in byid]
    else:
        out["questions"] = [q_public(byid[i], att.option_orders.get(i)) for i in att.question_ids if i in byid]
    return out


def _own(db, user, aid) -> ExamAttempt:
    a = db.get(ExamAttempt, aid)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    return a


@router.get("/attempts/{aid}")
def get_attempt(aid: str, user: User = Depends(require_access), db: Session = Depends(get_db)):
    a = _own(db, user, aid)
    if not a.submitted_at and a.time_limit_s is not None and _remaining(a) < -GRACE_S:
        _grade(db, a, a.answers, expired=True)
    return _attempt_view(db, a)


class SaveIn(BaseModel):
    answers: dict[str, list[int] | int | None]


@router.put("/attempts/{aid}/answers")
def save_answers(aid: str, body: SaveIn, user: User = Depends(require_access), db: Session = Depends(get_db)):
    a = _own(db, user, aid)
    if a.submitted_at:
        raise HTTPException(409, "Attempt already submitted")
    if a.time_limit_s is not None and _remaining(a) < -GRACE_S:
        _grade(db, a, a.answers, expired=True)
        raise HTTPException(409, "Time expired; attempt was submitted automatically")
    a.answers = {**a.answers, **{k: v for k, v in body.answers.items() if k in a.question_ids}}
    db.commit()
    return {"saved": True, "seconds_remaining": _remaining(a)}


def _grade(db, att: ExamAttempt, answers: dict, expired=False):
    score, mx = 0.0, 0.0
    by_cat: dict[str, list[float]] = {}
    for qid in att.question_ids:
        q = db.get(Question, qid)
        ans = answers.get(qid)
        if q.qtype == "mcq":
            order = att.option_orders.get(qid) or list(range(len(q.options)))
            picked = ans if isinstance(ans, list) else ([ans] if isinstance(ans, int) else [])
            try:
                orig = sorted(order[p] for p in picked)
            except IndexError:
                orig = []
            got = 1.0 if orig and orig == sorted(q.correct) else 0.0
            m = 1.0
        else:  # structured/case: self-marked count of marking points achieved
            m = float(len(q.marking_points or []) or 1)
            got = min(m, max(0.0, float(ans))) if isinstance(ans, (int, float)) else 0.0
        score += got
        mx += m
        c = by_cat.setdefault(q.category, [0.0, 0.0])
        c[0] += got
        c[1] += m
    att.answers = answers
    att.submitted_at = utcnow()
    att.expired = expired
    att.score, att.max_score = score, mx
    att.breakdown = {k: {"score": v[0], "max": v[1], "percent": round(v[0] / v[1] * 100, 1) if v[1] else 0} for k, v in by_cat.items()}
    db.commit()


@router.post("/attempts/{aid}/submit")
def submit(aid: str, body: SaveIn | None = None, user: User = Depends(require_access), db: Session = Depends(get_db)):
    a = _own(db, user, aid)
    if a.submitted_at:
        return _attempt_view(db, a)  # idempotent
    expired = a.time_limit_s is not None and _remaining(a) < -GRACE_S
    answers = dict(a.answers)
    if body and not expired:  # late answers beyond the grace window are ignored
        answers.update({k: v for k, v in body.answers.items() if k in a.question_ids})
    _grade(db, a, answers, expired=expired)
    return _attempt_view(db, a)


@router.get("/attempts")
def attempts(user: User = Depends(require_access), db: Session = Depends(get_db)):
    rows = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user.id).order_by(ExamAttempt.started_at.desc()).limit(50)).all()
    return [{"id": a.id, "exam": a.exam, "mode": a.mode, "started_at": a.started_at, "submitted_at": a.submitted_at,
             "score": a.score, "max_score": a.max_score, "questions": len(a.question_ids)} for a in rows]


@router.get("/analytics")
def analytics(exam: str | None = None, user: User = Depends(require_access), db: Session = Depends(get_db)):
    stmt = select(ExamAttempt).where(ExamAttempt.user_id == user.id, ExamAttempt.submitted_at.is_not(None))
    if exam:
        stmt = stmt.where(ExamAttempt.exam == exam)
    atts = db.scalars(stmt.order_by(ExamAttempt.submitted_at)).all()
    cats: dict[str, list[float]] = {}
    for a in atts:
        for k, v in (a.breakdown or {}).items():
            c = cats.setdefault(k, [0.0, 0.0])
            c[0] += v["score"]
            c[1] += v["max"]
    by_cat = sorted(({"category": k, "score": v[0], "max": v[1], "percent": round(v[0] / v[1] * 100, 1)} for k, v in cats.items() if v[1]),
                    key=lambda x: x["percent"])
    trend = [{"id": a.id, "date": a.submitted_at, "percent": round(a.score / a.max_score * 100, 1) if a.max_score else 0, "exam": a.exam} for a in atts]
    return {"attempts": len(atts), "average_percent": round(sum(t["percent"] for t in trend) / len(trend), 1) if trend else None,
            "best_percent": max((t["percent"] for t in trend), default=None), "by_category": by_cat,
            "weakest": by_cat[:3], "trend": trend}
