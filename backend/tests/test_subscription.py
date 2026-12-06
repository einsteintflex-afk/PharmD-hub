from datetime import timedelta
from sqlalchemy import select
from app.models import User, Subscription, TrialClaim, Payment, utcnow
from app.services.subscription import compute_access, grant_subscription, start_trial
from conftest import PASSWORD, make_user, login, expire_trial, last_mail_token


def test_trial_is_exactly_five_days_with_stored_timestamps(db):
    u = make_user(db, "t@example.com")
    assert u.trial_started_at and u.trial_expires_at
    assert u.trial_expires_at - u.trial_started_at == timedelta(days=5)
    a = compute_access(db, u)
    assert a["state"] == "trial_active" and a["has_access"]
    assert 4.99 * 86400 < a["seconds_remaining"] <= 5 * 86400


def test_trial_gives_full_access_to_all_premium_endpoints(client, student, seeded):
    _, h = student
    for path in ("/api/drugs", "/api/calculators", "/api/exams/filters", "/api/topics/hypertension", "/api/exams/analytics"):
        assert client.get(path, headers=h).status_code == 200, path


def test_trial_expiry_locks_premium_but_not_account_pages(client, student, db, seeded):
    u, h = student
    expire_trial(db, u)
    assert compute_access(db, db.get(User, u.id))["state"] == "trial_expired"
    for path in ("/api/drugs", "/api/topics/hypertension", "/api/exams/filters", "/api/calculators", "/api/topics/hypertension/pdf",
                 "/api/exams/analytics"):
        r = client.get(path, headers=h)
        assert r.status_code == 402, path
        assert r.json()["detail"]["state"] == "trial_expired"
    assert client.post("/api/calculators/bmi", headers=h, json={"weight_kg": 70, "height_cm": 170}).status_code == 402
    assert client.post("/api/exams/start", headers=h, json={"exam": "pasco"}).status_code == 402
    assert client.post("/api/sync", headers=h, json={"ops": []}).status_code == 402
    # still allowed: account, subscription, payment history, support, catalogue
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.get("/api/subscription", headers=h).status_code == 200
    assert client.get("/api/payments", headers=h).status_code == 200
    assert client.post("/api/support", headers=h, json={"subject": "Help me", "message": "My access expired"}).status_code == 201
    assert client.get("/api/rotations", headers=h).status_code == 200
    assert client.get("/api/rotations/internal-medicine", headers=h).status_code == 200


def test_trial_not_restarted_on_relogin_or_other_device(client, db):
    u = make_user(db, "once@example.com")
    first = (u.trial_started_at, u.trial_expires_at)
    for _ in range(3):
        login(client, "once@example.com")
    db.expire_all()
    u2 = db.get(User, u.id)
    assert (u2.trial_started_at, u2.trial_expires_at) == first
    assert start_trial(db, u2) is False  # second call is a no-op
    assert len(db.scalars(select(TrialClaim)).all()) == 1


def test_duplicate_account_trial_prevention_email_aliases(db):
    make_user(db, "john.doe+a@gmail.com")
    u2 = make_user(db, "johndoe@gmail.com")  # same Gmail mailbox
    assert u2.trial_started_at is None and "e-mail" in u2.trial_denied_reason
    u3 = make_user(db, "j.o.h.n.d.o.e+zzz@googlemail.com")
    assert u3.trial_started_at is None
    assert compute_access(db, u3)["state"] == "trial_expired"


def test_duplicate_account_trial_prevention_same_device(db):
    make_user(db, "one@example.com", device="devhash1")
    u2 = make_user(db, "two@example.com", device="devhash1")
    assert u2.trial_started_at is None and "device" in u2.trial_denied_reason


def test_trial_ip_limit(client, db):
    from app.config import get_settings
    get_settings().trial_max_per_ip_per_day = 2
    try:
        outs = []
        for i in range(3):
            u = make_user(db, f"ip{i}@example.com", trial=False)
            u.signup_ip_hash = "same-ip"
            db.commit()
            outs.append(start_trial(db, u))
            db.commit()
        assert outs == [True, True, False]
    finally:
        get_settings().trial_max_per_ip_per_day = 50


def test_unverified_user_gets_no_trial_until_verification(client, db):
    client.post("/api/auth/register", json={"email": "u@example.com", "password": PASSWORD, "full_name": "Un Verified"})
    u = db.scalar(select(User).where(User.email == "u@example.com"))
    assert u.trial_started_at is None
    assert compute_access(db, u)["has_access"] is False


def test_paid_30_days_and_expiry(db):
    u = make_user(db, "paid@example.com")
    expire_trial(db, u)
    now = utcnow()
    s = grant_subscription(db, u.id, None, source="admin_grant", now=now)
    db.commit()
    assert s.ends_at - s.starts_at == timedelta(days=30)
    u = db.get(User, u.id)
    assert compute_access(db, u, now + timedelta(days=29, hours=23))["state"] == "paid_active"
    a = compute_access(db, u, now + timedelta(days=30, minutes=1))
    assert a["state"] == "paid_expired" and a["has_access"] is False


def test_renewal_stacks_after_current_period(db):
    u = make_user(db, "renew@example.com")
    now = utcnow()
    s1 = grant_subscription(db, u.id, None, source="admin_grant", now=now)
    db.commit()
    s2 = grant_subscription(db, u.id, None, source="admin_grant", now=now + timedelta(days=10))
    db.commit()
    assert s2.starts_at == s1.ends_at and s2.ends_at - s1.starts_at == timedelta(days=60)


def test_suspended_user_denied(client, db, seeded):
    u = make_user(db, "sus@example.com")
    h = login(client, "sus@example.com")
    u.status = "suspended"
    db.commit()
    assert compute_access(db, db.get(User, u.id))["state"] == "suspended"
    assert client.get("/api/drugs", headers=h).status_code == 402
    assert client.get("/api/subscription", headers=h).status_code == 200


def test_payment_pending_and_failed_states_do_not_grant_access(db):
    u = make_user(db, "pp@example.com")
    expire_trial(db, u)
    u = db.get(User, u.id)
    p = Payment(user_id=u.id, reference="R1", amount=7990, status="pending")
    db.add(p)
    db.commit()
    a = compute_access(db, u)
    assert a["state"] == "payment_pending" and not a["has_access"]
    p.status = "failed"
    db.commit()
    a = compute_access(db, u)
    assert a["state"] == "payment_failed" and not a["has_access"]


def test_all_seven_states_reachable(db):
    from app.services.subscription import STATES
    assert set(STATES) == {"trial_active", "trial_expired", "paid_active", "paid_expired", "payment_pending", "payment_failed", "suspended"}


def test_admin_never_locked_out(db):
    a = make_user(db, "ad@example.com", role="admin")
    assert compute_access(db, a)["has_access"] is True


def test_price_constants(client, student):
    _, h = student
    r = client.get("/api/subscription", headers=h).json()
    assert r["price"]["amount"] == 7990 and r["price"]["currency"] == "GHS" and r["price"]["days"] == 30 and r["price"]["display"] == "GH₵79.90"
