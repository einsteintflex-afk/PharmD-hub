"""Paystack integration: initialise, verify, webhook signature, and idempotent fulfilment.

Never trusts the browser: a subscription is only activated after the server has called
Paystack's verify endpoint and checked reference, amount, currency, status and customer.
"""
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Payment, User, utcnow
from .subscription import grant_subscription
from .audit import audit

log = logging.getLogger("pharmd.paystack")


class PaystackError(Exception):
    """Network / API failure talking to Paystack (payment must stay pending)."""


class PaystackClient:
    def __init__(self):
        self.s = get_settings()

    def _headers(self):
        if not self.s.paystack_secret_key:
            raise PaystackError("Paystack is not configured (PAYSTACK_SECRET_KEY missing)")
        return {"Authorization": f"Bearer {self.s.paystack_secret_key}", "Content-Type": "application/json"}

    def _request(self, method: str, path: str, **kw) -> dict:
        try:
            r = httpx.request(method, self.s.paystack_base_url.rstrip("/") + path, headers=self._headers(), timeout=20, **kw)
        except httpx.HTTPError as e:
            raise PaystackError(f"network error: {type(e).__name__}") from e
        try:
            body = r.json()
        except ValueError:
            raise PaystackError(f"non-JSON response ({r.status_code})")
        if r.status_code >= 400 or not body.get("status"):
            raise PaystackError(f"{r.status_code}: {body.get('message', 'error')}")
        return body["data"]

    def initialize(self, *, email: str, amount: int, reference: str, callback_url: str, metadata: dict) -> dict:
        return self._request("POST", "/transaction/initialize", json={
            "email": email, "amount": amount, "currency": "GHS", "reference": reference,
            "callback_url": callback_url, "metadata": metadata})

    def verify(self, reference: str) -> dict:
        from urllib.parse import quote
        return self._request("GET", f"/transaction/verify/{quote(reference, safe='')}")

    def ping(self) -> dict:
        return self._request("GET", "/bank", params={"country": "ghana", "perPage": 1})


_client_factory = PaystackClient


def get_paystack():
    return _client_factory()


def set_client_factory(f):  # used by tests
    global _client_factory
    _client_factory = f


def new_reference() -> str:
    return "PHM-" + datetime.now(timezone.utc).strftime("%Y%m%d") + "-" + secrets.token_hex(8).upper()


def verify_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    """Paystack signs the raw request body with HMAC-SHA512 using the secret key (x-paystack-signature)."""
    secret = get_settings().webhook_secret
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


def create_payment(db: Session, user: User, callback_url: str) -> Payment:
    s = get_settings()
    ref = new_reference()
    pay = Payment(user_id=user.id, reference=ref, amount=s.subscription_price_pesewas, currency=s.currency,
                  status="pending", mode=s.paystack_mode)
    db.add(pay)
    db.flush()
    try:
        data = get_paystack().initialize(email=user.email, amount=pay.amount, reference=ref, callback_url=callback_url,
                                         metadata={"user_id": user.id, "purpose": "subscription_30d",
                                                   "cancel_action": s.frontend_url + "/subscription"})
    except PaystackError as e:
        pay.status = "failed"
        pay.gateway_response = f"initialisation failed: {e}"[:300]
        db.commit()
        raise
    pay.access_code = data.get("access_code")
    pay.authorization_url = data.get("authorization_url")
    db.commit()
    return pay


FAILED_STATUSES = {"failed", "reversed"}
ABANDONED = {"abandoned"}
PENDING = {"pending", "ongoing", "processing", "queued"}


def _receipt_no(pay: Payment) -> str:
    return "RCT-" + (pay.paid_at or utcnow()).strftime("%Y%m") + "-" + pay.id[:8].upper()


def fulfil_payment(db: Session, reference: str, source: str = "callback") -> Payment | None:
    """Verify with Paystack and, if (and only if) everything matches, activate the subscription.

    Idempotent and safe under concurrency: the payment row is locked FOR UPDATE and `fulfilled`
    is checked after the lock, so repeated callbacks/webhooks can never grant two periods."""
    pay = db.scalar(select(Payment).where(Payment.reference == reference).with_for_update())
    if pay is None:
        return None
    if pay.fulfilled or pay.status in ("success", "failed", "flagged"):
        db.rollback()  # release the lock
        return pay
    try:
        data = get_paystack().verify(reference)
    except PaystackError as e:
        pay.last_verify_error = str(e)[:300]
        db.commit()
        return pay  # stays pending; will be retried by callback poll / reconcile job
    pay.last_verify_error = None
    pay.verified_at = utcnow()
    pay.raw = {k: data.get(k) for k in ("id", "status", "reference", "amount", "currency", "channel",
                                        "gateway_response", "paid_at", "created_at")}
    pay.gateway_response = (data.get("gateway_response") or "")[:300]
    status = (data.get("status") or "").lower()

    if status == "success":
        email_ok = (data.get("customer", {}).get("email") or "").lower() == pay.user.email.lower()
        meta = data.get("metadata") or {}
        meta_user = meta.get("user_id") if isinstance(meta, dict) else None
        problems = []
        if data.get("reference") != pay.reference:
            problems.append("reference mismatch")
        if int(data.get("amount") or -1) != pay.amount:
            problems.append(f"amount mismatch (expected {pay.amount}, got {data.get('amount')})")
        if (data.get("currency") or "").upper() != pay.currency:
            problems.append("currency mismatch")
        if not email_ok:
            problems.append("customer email mismatch")
        if meta_user and meta_user != pay.user_id:
            problems.append("user mismatch")
        if problems:
            pay.status = "flagged"
            pay.gateway_response = ("; ".join(problems))[:300]
            audit(db, None, "payment.flagged", "payment", pay.id, {"reference": reference, "problems": problems, "source": source})
            log.warning("payment %s flagged: %s", reference, problems)
            db.commit()
            return pay
        pay.status = "success"
        pay.paystack_id = str(data.get("id"))
        pay.channel = data.get("channel")
        paid = data.get("paid_at")
        try:
            pay.paid_at = datetime.fromisoformat(paid.replace("Z", "+00:00")) if paid else utcnow()
        except ValueError:
            pay.paid_at = utcnow()
        pay.receipt_number = _receipt_no(pay)
        pay.fulfilled = True
        grant_subscription(db, pay.user_id, pay)
        audit(db, None, "payment.success", "payment", pay.id, {"reference": reference, "source": source})
    elif status in FAILED_STATUSES:
        pay.status = "failed"
        audit(db, None, "payment.failed", "payment", pay.id, {"reference": reference, "source": source})
    elif status in ABANDONED:
        # Paystack reports "abandoned" for a checkout that has not (yet) been paid. Keep it pending for
        # 24 h so a late payment is still honoured; afterwards show it as abandoned (still re-verifiable).
        age = utcnow() - (pay.created_at if pay.created_at.tzinfo else pay.created_at.replace(tzinfo=timezone.utc))
        pay.status = "abandoned" if age > timedelta(hours=24) else "pending"
    # else: still pending — leave untouched
    db.commit()
    return pay


def reconcile_pending(db: Session, older_than_minutes: int = 2) -> int:
    """Re-verify pending payments (covers lost callbacks/webhooks and network interruptions)."""
    cutoff = utcnow() - timedelta(minutes=older_than_minutes)
    refs = db.scalars(select(Payment.reference).where(Payment.status.in_(["pending", "abandoned"]), Payment.created_at < cutoff,
                                                      Payment.authorization_url.is_not(None))).all()
    for r in refs:
        fulfil_payment(db, r, "reconcile")
    return len(refs)
