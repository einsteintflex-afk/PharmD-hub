"""DEV/TEST ONLY helper: create an administrator with a known password in a throw-away database for e2e runs."""
import sys
from sqlalchemy import select
from app.db import session_factory
from app.models import User
from app.security import hash_password, normalize_email

email, pw = sys.argv[1].lower(), sys.argv[2]
with session_factory()() as db:
    u = db.scalar(select(User).where(User.email == email))
    if not u:
        db.add(User(email=email, normalized_email=normalize_email(email), password_hash=hash_password(pw), full_name="E2E Admin", role="admin", email_verified=True))
        db.commit()
print("ok")
