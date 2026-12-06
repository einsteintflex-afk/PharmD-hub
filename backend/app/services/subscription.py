"""Subscription state machine. The single source of truth for access decisions."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..config import get_settings
from ..models import User, Subscription, Payment, TrialClaim, utcnow
from ..security import normalize_email

STATES = ["trial_active", "trial_expired", "paid_active", "paid_expired", "payment_pending",
          "payment_failed", "suspended"]
ACCESS_STATES = {"trial_active", "paid_active"}


def _aware(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def active_subscription_end(db: Session, user_id: str, now: datetime):
    return db.scalar(select(func.max(Subscription.ends_at)).where(
        Subscription.user_id == user_id, Subscription.starts_at <= now, Subscription.ends_at > now))


def compute_access(db: Session, user: User, now: datetime | None = None) -> dict:
    now = now or utcnow()
    trial_end = _aware(user.trial_expires_at)
    paid_end = _aware(active_subscription_end(db, user.id, now))
    ever_paid = db.scalar(select(func.count(Subscription.id)).where(Subscription.user_id == user.id)) > 0
    latest_payment = db.scalar(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(1))

    if user.role == "admin":
        state = "paid_active"  # administrators are never locked out of the platform
        return _out(state, True, None, None, user, now, admin=True)
    if user.status == "suspended":
        return _out("suspended", False, trial_end, paid_end, user, now)
    if not user.email_verified:
        return _out("trial_expired", False, trial_end, paid_end, user, now, unverified=True)
    if paid_end:
        return _out("paid_active", True, trial_end, paid_end, user, now)
    if trial_end and trial_end > now:
        return _out("trial_active", True, trial_end, paid_end, user, now)
    if latest_payment and latest_payment.status == "pending" and (now - _aware(latest_payment.created_at)) < timedelta(hours=24):
        return _out("payment_pending", False, trial_end, paid_end, user, now)
    if latest_payment and latest_payment.status in ("failed", "abandoned", "flagged") and \
            (now - _aware(latest_payment.created_at)) < timedelta(hours=24):
        return _out("payment_failed", False, trial_end, paid_end, user, now)
    return _out("paid_expired" if ever_paid else "trial_expired", False, trial_end, paid_end, user, now)


def _out(state, has_access, trial_end, paid_end, user, now, admin=False, unverified=False):
    end = paid_end if state == "paid_active" else trial_end if state == "trial_active" else None
    return {
        "state": state, "has_access": has_access, "is_admin": admin, "email_unverified": unverified,
        "trial_started_at": user.trial_started_at, "trial_expires_at": trial_end,
        "subscription_expires_at": paid_end,
        "access_ends_at": end,
        "seconds_remaining": max(0, int((end - now).total_seconds())) if end else 0,
        "trial_denied_reason": user.trial_denied_reason,
        "price_pesewas": get_settings().subscription_price_pesewas, "currency": get_settings().currency,
    }


def start_trial(db: Session, user: User, now: datetime | None = None) -> bool:
    """Start the one-off trial for a user. Called when the e-mail address is verified.

    Returns True if a trial was granted. Uses unique constraints on TrialClaim so it is
    race-safe and can never be repeated (logout/login, new device, +alias or gmail-dot e-mails)."""
    now = now or utcnow()
    s = get_settings()
    if user.trial_started_at or user.role == "admin":
        return False
    norm = normalize_email(user.email)
    if db.scalar(select(TrialClaim).where(TrialClaim.normalized_email == norm)):
        user.trial_denied_reason = "A free trial has already been used with this e-mail address"
        return False
    if user.signup_device_hash and db.scalar(select(TrialClaim).where(TrialClaim.device_hash == user.signup_device_hash)):
        user.trial_denied_reason = "A free trial has already been used on this device"
        return False
    if user.signup_ip_hash:
        recent = db.scalar(select(func.count(TrialClaim.id)).where(
            TrialClaim.ip_hash == user.signup_ip_hash, TrialClaim.claimed_at > now - timedelta(days=1)))
        if recent >= s.trial_max_per_ip_per_day:
            user.trial_denied_reason = "Too many trials were started from this network today; please subscribe or contact support"
            return False
    user.trial_started_at = now
    user.trial_expires_at = now + timedelta(days=s.trial_days)
    db.add(TrialClaim(user_id=user.id, normalized_email=norm, device_hash=user.signup_device_hash,
                      ip_hash=user.signup_ip_hash, claimed_at=now))
    return True


def grant_subscription(db: Session, user_id: str, payment: Payment | None, source="paystack",
                       now: datetime | None = None, days: int | None = None) -> Subscription:
    """Add a 30-day period. Renewals stack: they start when the current period ends."""
    now = now or utcnow()
    days = days or get_settings().subscription_days
    current_end = _aware(active_subscription_end(db, user_id, now))
    start = current_end if current_end else now
    sub = Subscription(user_id=user_id, payment_id=payment.id if payment else None, source=source,
                       starts_at=start, ends_at=start + timedelta(days=days))
    db.add(sub)
    return sub
