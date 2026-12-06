"""All SQLAlchemy models."""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from sqlalchemy import (String, Integer, Boolean, DateTime, ForeignKey, Text, JSON, UniqueConstraint,
                        Index, BigInteger, Float, LargeBinary)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> str:
    return uuid.uuid4().hex


def TS(**kw):
    return mapped_column(DateTime(timezone=True), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    normalized_email: Mapped[str] = mapped_column(String(320), index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(200))
    university: Mapped[str | None] = mapped_column(String(200), nullable=True)
    role: Mapped[str] = mapped_column(String(20), default="student")  # student|admin
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|suspended
    suspension_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = TS(default=utcnow)
    last_login_at: Mapped[datetime | None] = TS(nullable=True)
    trial_started_at: Mapped[datetime | None] = TS(nullable=True)
    trial_expires_at: Mapped[datetime | None] = TS(nullable=True)
    trial_denied_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    signup_device_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    signup_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class TrialClaim(Base):
    """One row per consumed trial. Unique keys make the trial once-only per person/device."""
    __tablename__ = "trial_claims"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    normalized_email: Mapped[str] = mapped_column(String(320), unique=True)
    device_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    claimed_at: Mapped[datetime] = TS(default=utcnow)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[str] = mapped_column(String(32), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = TS()
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = TS(default=utcnow)


class EmailToken(Base):
    __tablename__ = "email_tokens"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    purpose: Mapped[str] = mapped_column(String(20))  # verify|reset|invite
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = TS()
    used_at: Mapped[datetime | None] = TS(nullable=True)


class Outbox(Base):
    """Dev/test mail sink (only written when SMTP is not configured and env != production)."""
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    to: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = TS(default=utcnow)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    reference: Mapped[str] = mapped_column(String(100), unique=True)
    amount: Mapped[int] = mapped_column(Integer)  # pesewas
    currency: Mapped[str] = mapped_column(String(3), default="GHS")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    # pending | success | failed | abandoned | flagged (mismatch)
    mode: Mapped[str] = mapped_column(String(10), default="test")
    access_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    authorization_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    paystack_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    channel: Mapped[str | None] = mapped_column(String(30), nullable=True)
    gateway_response: Mapped[str | None] = mapped_column(String(300), nullable=True)
    receipt_number: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    fulfilled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = TS(default=utcnow)
    paid_at: Mapped[datetime | None] = TS(nullable=True)
    verified_at: Mapped[datetime | None] = TS(nullable=True)
    last_verify_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    user: Mapped[User] = relationship()


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    payment_id: Mapped[str | None] = mapped_column(ForeignKey("payments.id"), unique=True, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="paystack")  # paystack|admin_grant
    starts_at: Mapped[datetime] = TS()
    ends_at: Mapped[datetime] = TS()
    created_at: Mapped[datetime] = TS(default=utcnow)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    body_hash: Mapped[str] = mapped_column(String(64), unique=True)
    event: Mapped[str] = mapped_column(String(60))
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    received_at: Mapped[datetime] = TS(default=utcnow)
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[str | None] = mapped_column(String(200), nullable=True)


class Rotation(Base):
    __tablename__ = "rotations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    icon: Mapped[str] = mapped_column(String(40), default="stethoscope")
    position: Mapped[int] = mapped_column(Integer, default=0)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    topics: Mapped[list["Topic"]] = relationship(back_populates="rotation")


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    rotation_id: Mapped[str] = mapped_column(ForeignKey("rotations.id"), index=True)
    specialty: Mapped[str] = mapped_column(String(100), index=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True)
    title: Mapped[str] = mapped_column(String(250), index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|published|archived
    is_premium: Mapped[bool] = mapped_column(Boolean, default=True)
    content_level: Mapped[str] = mapped_column(String(20), default="outline")  # outline|partial|complete
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = TS(default=utcnow)
    updated_at: Mapped[datetime] = TS(default=utcnow, onupdate=utcnow)
    published_at: Mapped[datetime | None] = TS(nullable=True)
    rotation: Mapped[Rotation] = relationship(back_populates="topics")
    __table_args__ = (Index("ix_topics_rot_status", "rotation_id", "status"),)


class TopicVersion(Base):
    __tablename__ = "topic_versions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(250))
    content: Mapped[dict] = mapped_column(JSON)
    edited_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = TS(default=utcnow)
    __table_args__ = (UniqueConstraint("topic_id", "version"),)


class FileAsset(Base):
    """Private stored file (PDF, image). Never served from a public static path."""
    __tablename__ = "file_assets"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(20))  # topic_pdf|guideline|image
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    guideline_id: Mapped[str | None] = mapped_column(ForeignKey("guidelines.id", ondelete="SET NULL"), nullable=True, index=True)
    origin: Mapped[str] = mapped_column(String(20), default="uploaded")  # generated|uploaded
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    title: Mapped[str] = mapped_column(String(250), default="")
    original_name: Mapped[str] = mapped_column(String(250))
    storage_key: Mapped[str] = mapped_column(String(100), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    is_premium: Mapped[bool] = mapped_column(Boolean, default=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = TS(default=utcnow)


class DownloadLog(Base):
    __tablename__ = "download_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("file_assets.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(10), default="download")  # download|preview
    created_at: Mapped[datetime] = TS(default=utcnow)


class TopicProgress(Base):
    __tablename__ = "topic_progress"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    sections_read: Mapped[list] = mapped_column(JSON, default=list)
    last_viewed_at: Mapped[datetime] = TS(default=utcnow)
    client_ts: Mapped[datetime | None] = TS(nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "topic_id"),)


class Bookmark(Base):
    __tablename__ = "bookmarks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # topic|question
    ref_id: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = TS(default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "kind", "ref_id"),)


class SyncOp(Base):
    __tablename__ = "sync_ops"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # client generated op id
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    applied_at: Mapped[datetime] = TS(default=utcnow)


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    exam: Mapped[str] = mapped_column(String(10), index=True)  # pasco|gppqe
    qtype: Mapped[str] = mapped_column(String(12), default="mcq")  # mcq|structured|case
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON, default=list)
    correct: Mapped[list] = mapped_column(JSON, default=list)  # indices of correct option(s)
    explanation: Mapped[str] = mapped_column(Text, default="")
    model_answer: Mapped[str] = mapped_column(Text, default="")  # structured/case
    marking_points: Mapped[list] = mapped_column(JSON, default=list)
    category: Mapped[str] = mapped_column(String(100), index=True)  # topic categorisation
    rotation_slug: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    difficulty: Mapped[str] = mapped_column(String(10), default="medium", index=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(200), default="Original practice question")
    is_original: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(12), default="published", index=True)
    references: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = TS(default=utcnow)


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    exam: Mapped[str] = mapped_column(String(10))
    mode: Mapped[str] = mapped_column(String(10), default="timed")  # timed|practice
    question_ids: Mapped[list] = mapped_column(JSON)
    option_orders: Mapped[dict] = mapped_column(JSON, default=dict)  # qid -> shuffled original indices
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = TS(default=utcnow)
    time_limit_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    submitted_at: Mapped[datetime | None] = TS(nullable=True)
    expired: Mapped[bool] = mapped_column(Boolean, default=False)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Drug(Base):
    __tablename__ = "drugs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    generic_name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    brand_names: Mapped[list] = mapped_column(JSON, default=list)
    therapeutic_class: Mapped[str] = mapped_column(String(200), default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)  # monograph fields
    status: Mapped[str] = mapped_column(String(12), default="published")
    updated_at: Mapped[datetime] = TS(default=utcnow, onupdate=utcnow)


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    drug_a_id: Mapped[str] = mapped_column(ForeignKey("drugs.id", ondelete="CASCADE"), index=True)
    drug_b_id: Mapped[str] = mapped_column(ForeignKey("drugs.id", ondelete="CASCADE"), index=True)
    severity: Mapped[str] = mapped_column(String(16))  # contraindicated|major|moderate|minor
    mechanism: Mapped[str] = mapped_column(Text, default="")
    consequence: Mapped[str] = mapped_column(Text, default="")
    management: Mapped[str] = mapped_column(Text, default="")
    monitoring: Mapped[str] = mapped_column(Text, default="")
    references: Mapped[list] = mapped_column(JSON, default=list)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)  # reviewed by an administrator
    status: Mapped[str] = mapped_column(String(12), default="published")
    __table_args__ = (UniqueConstraint("drug_a_id", "drug_b_id"),)


class Guideline(Base):
    __tablename__ = "guidelines"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    title: Mapped[str] = mapped_column(String(300), index=True)
    organisation: Mapped[str] = mapped_column(String(100), index=True)
    category: Mapped[str] = mapped_column(String(100), index=True)
    published_on: Mapped[str | None] = mapped_column(String(20), nullable=True)  # ISO date or year
    version_info: Mapped[str] = mapped_column(String(100), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    licence_note: Mapped[str] = mapped_column(String(300), default="Link only; document not reproduced.")
    summary: Mapped[str] = mapped_column(Text, default="")
    update_history: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="published")
    created_at: Mapped[datetime] = TS(default=utcnow)


class NewsSource(Base):
    __tablename__ = "news_sources"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(100))
    feed_url: Mapped[str] = mapped_column(String(500), unique=True)
    category: Mapped[str] = mapped_column(String(50), default="public-health")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_fetched_at: Mapped[datetime | None] = TS(nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)


class NewsItem(Base):
    __tablename__ = "news_items"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("news_sources.id", ondelete="SET NULL"), nullable=True)
    source_name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(400), index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(600), unique=True)
    category: Mapped[str] = mapped_column(String(50), default="public-health", index=True)
    published_at: Mapped[datetime] = TS(index=True)
    manual: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default="published")


class Announcement(Base):
    __tablename__ = "announcements"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(10), default="info")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = TS(default=utcnow)


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="open")
    admin_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = TS(default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = TS(default=utcnow, index=True)
