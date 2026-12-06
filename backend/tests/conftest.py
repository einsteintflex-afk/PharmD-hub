import os
import hmac
import hashlib
import json
import re

os.environ.update({
    "APP_ENV": "test",
    "JWT_SECRET": "test-secret-" + "x" * 40,
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://pharmd:pharmd@localhost:5432/pharmd_test"),
    "PAYSTACK_MODE": "test",
    "PAYSTACK_SECRET_KEY": "sk_test_unit_test_key_000000",
    "PAYSTACK_PUBLIC_KEY": "pk_test_unit_test_key_000000",
    "STORAGE_DIR": "/tmp/pharmd_test_storage",
    "FRONTEND_URL": "http://localhost:5173",
    "API_PUBLIC_URL": "http://testserver",
    "SETUP_TOKEN": "setup-token-for-tests-0123456789",
    "RATE_LIMIT_ENABLED": "false",
    "TRIAL_MAX_PER_IP_PER_DAY": "50",
})

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text, select

from app.config import reset_settings, get_settings
reset_settings()
from app.db import get_engine, session_factory, Base
from app.main import create_app
from app.models import User, Outbox, utcnow
from app.security import hash_password, normalize_email
from app.services import paystack as ps
from app.services import ratelimit

PASSWORD = "Str0ngPassw0rd"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    """Build the schema through the real Alembic migrations (so migrations are tested too)."""
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("drop schema public cascade; create schema public;"))
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    eng = get_engine()
    with eng.begin() as c:
        tables = [t.name for t in Base.metadata.sorted_tables]
        c.execute(text("truncate " + ", ".join(tables) + " restart identity cascade"))
    ratelimit.reset()
    import shutil
    shutil.rmtree(get_settings().storage_dir, ignore_errors=True)
    yield


@pytest.fixture
def db():
    s = session_factory()()
    yield s
    s.close()


class FakePaystack:
    """In-memory stand-in for Paystack's API. Real network calls are impossible in this sandbox."""

    def __init__(self):
        self.tx = {}
        self.fail_network = False
        self.init_calls = []

    def initialize(self, *, email, amount, reference, callback_url, metadata):
        self.init_calls.append(dict(email=email, amount=amount, reference=reference, callback_url=callback_url, metadata=metadata))
        self.tx[reference] = {"status": "abandoned", "reference": reference, "amount": amount, "currency": "GHS", "id": 900000 + len(self.tx),
                              "customer": {"email": email}, "metadata": metadata, "channel": "mobile_money", "paid_at": None,
                              "gateway_response": "Pending", "_pending": True}
        return {"authorization_url": f"https://checkout.paystack.com/{reference}", "access_code": "ac_" + reference[-6:], "reference": reference}

    def verify(self, reference):
        if self.fail_network:
            raise ps.PaystackError("network error: ConnectTimeout")
        if reference not in self.tx:
            raise ps.PaystackError("404: Transaction reference not found")
        t = dict(self.tx[reference])
        t.pop("_pending", None)
        return t

    def ping(self):
        if self.fail_network:
            raise ps.PaystackError("network error")
        return {}

    # test helpers
    def complete(self, ref, status="success", amount=None, currency=None, email=None, user_id=None):
        t = self.tx[ref]
        t["status"] = status
        t["gateway_response"] = "Successful" if status == "success" else "Declined"
        t["paid_at"] = "2026-12-06T10:00:00.000Z" if status == "success" else None
        if amount is not None: t["amount"] = amount
        if currency: t["currency"] = currency
        if email: t["customer"] = {"email": email}
        if user_id: t["metadata"] = {"user_id": user_id}


@pytest.fixture
def fake_ps():
    f = FakePaystack()
    ps.set_client_factory(lambda: f)
    yield f
    ps.set_client_factory(ps.PaystackClient)


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app) as c:
        yield c


def sign(body: bytes, secret=None) -> str:
    return hmac.new((secret or get_settings().paystack_secret_key).encode(), body, hashlib.sha512).hexdigest()


def make_user(db, email, password=PASSWORD, role="student", verified=True, trial=True, name="Test Student", device=None):
    from app.services.subscription import start_trial
    u = User(email=email.lower(), normalized_email=normalize_email(email), password_hash=hash_password(password), full_name=name, role=role,
             email_verified=verified, signup_device_hash=device)
    db.add(u)
    db.flush()
    if verified and trial and role == "student":
        start_trial(db, u)
    db.commit()
    return u


def login(client, email, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture
def student(db, client):
    u = make_user(db, "student@example.com")
    return u, login(client, "student@example.com")


@pytest.fixture
def admin(db, client):
    u = make_user(db, "admin@example.com", role="admin", name="Admin")
    return u, login(client, "admin@example.com")


@pytest.fixture
def seeded(db):
    from app.seed.loader import seed_all
    return seed_all(db)


def expire_trial(db, user):
    from datetime import timedelta
    u = db.get(User, user.id)
    u.trial_expires_at = utcnow() - timedelta(minutes=1)
    u.trial_started_at = utcnow() - timedelta(days=6)
    db.commit()


def last_mail_token(db, to, key):
    m = db.scalars(select(Outbox).where(Outbox.to == to.lower()).order_by(Outbox.id.desc())).first()
    assert m, "no email sent"
    mt = re.search(key + r"=([\w\-]+)", m.body)
    assert mt, m.body
    return mt.group(1)
