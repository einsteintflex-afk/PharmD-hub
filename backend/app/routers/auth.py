import logging
from datetime import timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Header
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..models import User, RefreshToken, EmailToken, utcnow, uid
from ..schemas import *
from ..security import (hash_password, verify_password, sha256, new_token, create_access_token, normalize_email, hmac_hash)
from ..services.audit import audit, client_ip
from ..services.email import send_email
from ..services.ratelimit import limit
from ..services.subscription import compute_access, start_trial

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("pharmd.auth")
COOKIE = "pharmd_refresh"
DUMMY_HASH = hash_password("dummy-password-1")  # constant-time-ish login for unknown e-mails


def _set_refresh(response: Response, db: Session, user: User, family: str | None = None):
    s = get_settings()
    raw = new_token()
    db.add(RefreshToken(user_id=user.id, family_id=family or uid(), token_hash=sha256(raw),
                        expires_at=utcnow() + timedelta(days=s.refresh_token_days)))
    response.set_cookie(COOKIE, raw, max_age=s.refresh_token_days * 86400, httponly=True, secure=s.is_prod,
                        samesite="lax", path="/api/auth")


def user_out(db: Session, u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "university": u.university, "role": u.role,
            "email_verified": u.email_verified, "created_at": u.created_at, "subscription": compute_access(db, u)}


def _issue_email_token(db: Session, user: User, purpose: str, hours: int) -> str:
    raw = new_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=sha256(raw), expires_at=utcnow() + timedelta(hours=hours)))
    return raw


@router.post("/register", status_code=201, dependencies=[Depends(limit("register", 10, 3600))])
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db), x_device_id: str | None = Header(default=None)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        # Same response shape as success to limit account enumeration.
        return {"message": "If this e-mail can be registered, a verification link has been sent."}
    ip = client_ip(request)
    user = User(email=email, normalized_email=normalize_email(email), password_hash=hash_password(body.password),
                full_name=body.full_name, university=body.university,
                signup_device_hash=hmac_hash("dev:" + x_device_id) if x_device_id and 8 <= len(x_device_id) <= 100 else None,
                signup_ip_hash=hmac_hash("ip:" + ip) if ip else None)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return {"message": "If this e-mail can be registered, a verification link has been sent."}
    raw = _issue_email_token(db, user, "verify", 48)
    send_email(db, user.email, "Verify your PharmD Clinical Hub account",
               f"Hello {user.full_name},\n\nConfirm your e-mail to start your 5-day free trial:\n"
               f"{get_settings().frontend_url}/verify-email?token={raw}\n\nThe link expires in 48 hours.")
    audit(db, user.id, "auth.register", "user", user.id, request=request)
    db.commit()
    return {"message": "If this e-mail can be registered, a verification link has been sent."}


@router.post("/verify-email")
def verify_email(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    t = db.scalar(select(EmailToken).where(EmailToken.token_hash == sha256(body.token), EmailToken.purpose == "verify").with_for_update())
    if not t or t.used_at or t.expires_at < utcnow():
        raise HTTPException(400, "This verification link is invalid or has expired")
    user = db.get(User, t.user_id)
    t.used_at = utcnow()
    user.email_verified = True
    granted = False
    try:
        with db.begin_nested():
            granted = start_trial(db, user)
            db.flush()
    except IntegrityError:
        granted = False
        user.trial_started_at = user.trial_expires_at = None
        user.trial_denied_reason = "A free trial has already been used"
    audit(db, user.id, "auth.verify_email", "user", user.id, {"trial_granted": granted}, request)
    db.commit()
    return {"verified": True, "trial_granted": granted, "trial_denied_reason": user.trial_denied_reason}


@router.post("/resend-verification", dependencies=[Depends(limit("resend", 5, 3600))])
def resend(body: EmailIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if u and not u.email_verified:
        raw = _issue_email_token(db, u, "verify", 48)
        send_email(db, u.email, "Verify your PharmD Clinical Hub account", f"{get_settings().frontend_url}/verify-email?token={raw}")
        db.commit()
    return {"message": "If the account exists and is unverified, a new link has been sent."}


@router.post("/login", dependencies=[Depends(limit("login", 10, 300))])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(body.password, u.password_hash if u else DUMMY_HASH)
    if not u or not ok:
        audit(db, u.id if u else None, "auth.login_failed", "user", u.id if u else None, request=request)
        db.commit()
        raise HTTPException(401, "Incorrect e-mail or password")
    u.last_login_at = utcnow()
    _set_refresh(response, db, u)
    audit(db, u.id, "auth.login", "user", u.id, request=request)
    db.commit()
    return {"access_token": create_access_token(u.id, u.role), "token_type": "bearer", "user": user_out(db, u)}


def _aware(d):
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


@router.post("/refresh", dependencies=[Depends(limit("refresh", 60, 300))])
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE)
    if not raw:
        raise HTTPException(401, "No session")
    t = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(raw)).with_for_update())
    if not t:
        raise HTTPException(401, "Invalid session")
    if t.revoked:
        # A token that was rotated moments ago is almost always a benign race (two tabs, or a page reload while a refresh was in flight),
        # so a short grace window is allowed. Any later reuse is treated as theft and the whole token family is revoked.
        newest = db.scalar(select(RefreshToken).where(RefreshToken.family_id == t.family_id).order_by(RefreshToken.created_at.desc()).limit(1))
        grace = timedelta(seconds=get_settings().refresh_reuse_grace_seconds)
        racing = newest is not None and not newest.revoked and t.expires_at >= utcnow() and _aware(newest.created_at) > utcnow() - grace
        if not racing:
            for x in db.scalars(select(RefreshToken).where(RefreshToken.family_id == t.family_id)):
                x.revoked = True
            audit(db, t.user_id, "auth.refresh_reuse_detected", "user", t.user_id, request=request)
            db.commit()
            raise HTTPException(401, "Session revoked")
    if t.expires_at < utcnow():
        raise HTTPException(401, "Session expired")
    u = db.get(User, t.user_id)
    if not u:
        raise HTTPException(401, "Invalid session")
    t.revoked = True
    _set_refresh(response, db, u, t.family_id)
    db.commit()
    return {"access_token": create_access_token(u.id, u.role), "token_type": "bearer", "user": user_out(db, u)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE)
    if raw:
        t = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(raw)))
        if t:
            for x in db.scalars(select(RefreshToken).where(RefreshToken.family_id == t.family_id)):
                x.revoked = True
            db.commit()
    response.delete_cookie(COOKIE, path="/api/auth")
    return {"ok": True}


@router.post("/forgot-password", dependencies=[Depends(limit("forgot", 5, 3600))])
def forgot(body: EmailIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if u:
        raw = _issue_email_token(db, u, "reset", 1)
        send_email(db, u.email, "Reset your PharmD Clinical Hub password",
                   f"Reset link (valid 1 hour): {get_settings().frontend_url}/reset-password?token={raw}\nIf you did not request this, ignore this e-mail.")
        db.commit()
    return {"message": "If an account exists for that e-mail, a reset link has been sent."}


@router.post("/reset-password", dependencies=[Depends(limit("reset", 10, 3600))])
def reset(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    t = db.scalar(select(EmailToken).where(EmailToken.token_hash == sha256(body.token), EmailToken.purpose == "reset").with_for_update())
    if not t or t.used_at or t.expires_at < utcnow():
        raise HTTPException(400, "This reset link is invalid or has expired")
    u = db.get(User, t.user_id)
    u.password_hash = hash_password(body.password)
    t.used_at = utcnow()
    for x in db.scalars(select(RefreshToken).where(RefreshToken.user_id == u.id)):
        x.revoked = True
    audit(db, u.id, "auth.password_reset", "user", u.id, request=request)
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, user)


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.full_name:
        user.full_name = clean(body.full_name)
    if body.university is not None:
        user.university = clean(body.university)
    db.commit()
    return user_out(db, user)


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    for x in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)):
        x.revoked = True
    audit(db, user.id, "auth.password_change", "user", user.id, request=request)
    db.commit()
    return {"ok": True}


@router.post("/accept-invite", dependencies=[Depends(limit("invite", 10, 3600))])
def accept_invite(body: AcceptInviteIn, request: Request, db: Session = Depends(get_db)):
    """Protected administrator-invitation flow: token issued by an existing admin."""
    t = db.scalar(select(EmailToken).where(EmailToken.token_hash == sha256(body.token), EmailToken.purpose == "invite").with_for_update())
    if not t or t.used_at or t.expires_at < utcnow() or not t.email:
        raise HTTPException(400, "This invitation is invalid or has expired")
    if db.scalar(select(User).where(User.email == t.email)):
        raise HTTPException(409, "An account with this e-mail already exists")
    u = User(email=t.email, normalized_email=normalize_email(t.email), password_hash=hash_password(body.password),
             full_name=clean(body.full_name), role="admin", email_verified=True)
    db.add(u)
    t.used_at = utcnow()
    db.flush()
    audit(db, u.id, "admin.invite_accepted", "user", u.id, request=request)
    db.commit()
    return {"ok": True}


@router.post("/setup-first-admin", dependencies=[Depends(limit("setup", 5, 3600))])
def setup_first_admin(body: RegisterIn, request: Request, db: Session = Depends(get_db), x_setup_token: str | None = Header(default=None)):
    """One-time bootstrap: works only while no administrator exists and SETUP_TOKEN matches."""
    import hmac
    st = get_settings().setup_token
    if len(st) < 24 or not x_setup_token or not hmac.compare_digest(st, x_setup_token):
        raise HTTPException(403, "Setup not permitted")
    if db.scalar(select(User.id).where(User.role == "admin").limit(1)):
        raise HTTPException(409, "An administrator already exists")
    u = User(email=body.email.lower(), normalized_email=normalize_email(body.email), password_hash=hash_password(body.password),
             full_name=body.full_name, role="admin", email_verified=True)
    db.add(u)
    db.flush()
    audit(db, u.id, "admin.first_admin_created", "user", u.id, request=request)
    db.commit()
    return {"ok": True}
