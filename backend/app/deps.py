from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session
from .db import get_db
from .models import User
from .security import decode_access_token
from .services.subscription import compute_access

bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, payload["sub"])
    if not user:
        raise HTTPException(401, "Account not found")
    return user  # role is always read from the DB, never trusted from the token


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator privileges required")
    return user


def require_access(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    """Subscription middleware: only trial-active / paid-active (or admin) users pass."""
    acc = compute_access(db, user)
    if not acc["has_access"]:
        raise HTTPException(402, detail={"code": "subscription_required", "state": acc["state"],
                                         "message": "An active trial or subscription is required for this content."})
    return user


def optional_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User | None:
    if not creds:
        return None
    try:
        return db.get(User, decode_access_token(creds.credentials)["sub"])
    except jwt.PyJWTError:
        return None
