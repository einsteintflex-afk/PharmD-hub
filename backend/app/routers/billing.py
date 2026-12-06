import json
import logging
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..models import Payment, Subscription, User, WebhookEvent, utcnow
from ..security import sha256
from ..services import paystack as ps
from ..services.audit import audit
from ..services.pdfgen import build_receipt_pdf
from ..services.ratelimit import limit
from ..services.subscription import compute_access

router = APIRouter(prefix="/api", tags=["billing"])
log = logging.getLogger("pharmd.billing")


def payment_out(p: Payment) -> dict:
    return {"reference": p.reference, "amount": p.amount, "currency": p.currency, "status": p.status, "created_at": p.created_at,
            "paid_at": p.paid_at, "channel": p.channel, "receipt_number": p.receipt_number, "gateway_response": p.gateway_response,
            "mode": p.mode}


@router.get("/subscription")
def subscription(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user.id).order_by(Subscription.starts_at.desc())).all()
    return {"access": compute_access(db, user), "price": {"amount": s.subscription_price_pesewas, "display": "GH₵79.90",
                                                           "currency": s.currency, "days": s.subscription_days},
            "periods": [{"starts_at": x.starts_at, "ends_at": x.ends_at, "source": x.source} for x in subs],
            "paystack_public_key": s.paystack_public_key or None, "mode": s.paystack_mode}


@router.post("/payments/initialize", dependencies=[Depends(limit("pay-init", 10, 600))])
def initialize(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.status == "suspended":
        raise HTTPException(403, "Account suspended; contact support")
    if not user.email_verified:
        raise HTTPException(403, "Verify your e-mail before subscribing")
    s = get_settings()
    cb = f"{s.api_public_url}/api/payments/callback"
    try:
        pay = ps.create_payment(db, user, cb)
    except ps.PaystackError as e:
        log.error("Paystack init failed: %s", e)
        raise HTTPException(502, "The payment service is unavailable right now. No charge was made; please try again.")
    audit(db, user.id, "payment.initialized", "payment", pay.id, {"reference": pay.reference}, request)
    db.commit()
    return {"reference": pay.reference, "authorization_url": pay.authorization_url, "amount": pay.amount, "currency": pay.currency}


@router.get("/payments/callback")
def callback(reference: str | None = None, trxref: str | None = None, db: Session = Depends(get_db)):
    """Browser lands here after Paystack checkout. Query data is NOT trusted: we re-verify server-side."""
    ref = reference or trxref
    fe = get_settings().frontend_url
    if not ref or len(ref) > 100:
        return RedirectResponse(f"{fe}/payment/confirm?error=invalid_reference", status_code=303)
    ps.fulfil_payment(db, ref, "callback")  # unknown references are simply ignored
    return RedirectResponse(f"{fe}/payment/confirm?reference={ref}", status_code=303)


def _own_payment(db, user, reference):
    p = db.scalar(select(Payment).where(Payment.reference == reference))
    if not p or (p.user_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Payment not found")
    return p


@router.get("/payments/{reference}")
def get_payment(reference: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _own_payment(db, user, reference)
    if p.status == "pending" and p.authorization_url:
        ps.fulfil_payment(db, reference, "poll")  # recovers lost callbacks / network blips
        db.refresh(p)
    return {**payment_out(p), "subscription": compute_access(db, user)}


@router.get("/payments")
def history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc())).all()
    return [payment_out(p) for p in rows]


@router.get("/payments/{reference}/receipt")
def receipt(reference: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _own_payment(db, user, reference)
    if p.status != "success":
        raise HTTPException(409, "A receipt is only available for successful payments")
    sub = db.scalar(select(Subscription).where(Subscription.payment_id == p.id))
    owner = db.get(User, p.user_id)
    pdf = build_receipt_pdf(receipt_no=p.receipt_number, reference=p.reference, name=owner.full_name, email=owner.email,
                            amount_pesewas=p.amount, currency=p.currency, paid_at=p.paid_at, channel=p.channel,
                            period_start=sub.starts_at if sub else None, period_end=sub.ends_at if sub else None)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="receipt-{p.receipt_number}.pdf"', "Cache-Control": "private, no-store"})


@router.post("/paystack/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not ps.verify_webhook_signature(raw, request.headers.get("x-paystack-signature")):
        log.warning("webhook rejected: bad signature")
        raise HTTPException(401, "Invalid signature")
    try:
        evt = json.loads(raw)
        event = str(evt.get("event", ""))[:60]
        ref = (evt.get("data") or {}).get("reference")
    except ValueError:
        raise HTTPException(400, "Malformed body")
    h = sha256(raw.decode("utf-8", "replace"))
    we = WebhookEvent(body_hash=h, event=event, reference=ref)
    db.add(we)
    try:
        db.commit()
    except IntegrityError:  # exact duplicate delivery
        db.rollback()
        return {"status": "duplicate"}
    result = "ignored"
    if event in ("charge.success", "charge.failed") and ref:
        # Never trust the payload: fulfil_payment re-verifies with Paystack and is idempotent.
        p = ps.fulfil_payment(db, ref, "webhook")
        result = p.status if p else "unknown_reference"
    we.processed = True
    we.result = result
    db.commit()
    return {"status": "ok"}
