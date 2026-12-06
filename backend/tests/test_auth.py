from sqlalchemy import select
from app.models import User, RefreshToken
from conftest import PASSWORD, make_user, login, last_mail_token


def register(client, email="new@example.com", pw=PASSWORD, device="device-12345678"):
    return client.post("/api/auth/register", json={"email": email, "password": pw, "full_name": "New Student"}, headers={"X-Device-Id": device})


def test_register_verify_login_flow(client, db):
    r = register(client)
    assert r.status_code == 201
    assert "token" not in r.text.lower()  # token is never returned to the browser, only e-mailed
    # cannot log in features before verification: login works but no premium access
    h = login(client, "new@example.com")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email_verified"] is False and me["subscription"]["has_access"] is False
    assert client.get("/api/drugs", headers=h).status_code == 402
    token = last_mail_token(db, "new@example.com", "token")
    v = client.post("/api/auth/verify-email", json={"token": token})
    assert v.status_code == 200 and v.json()["trial_granted"] is True
    me = client.get("/api/auth/me", headers=h).json()
    assert me["subscription"]["state"] == "trial_active" and me["subscription"]["has_access"] is True
    # token single-use
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400


def test_register_validation(client):
    assert register(client, pw="short1").status_code == 422
    assert register(client, pw="nodigitsatall").status_code == 422
    assert client.post("/api/auth/register", json={"email": "bad", "password": PASSWORD, "full_name": "X Y"}).status_code == 422


def test_duplicate_email_does_not_leak(client, db):
    register(client)
    r = register(client)
    assert r.status_code == 201  # same response: no account enumeration
    assert len(db.scalars(select(User)).all()) == 1


def test_login_wrong_password_and_unknown(client, db):
    make_user(db, "a@example.com")
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "WrongPassw0rd"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}).status_code == 401


def test_password_hashed_not_plain(db):
    u = make_user(db, "h@example.com")
    assert u.password_hash.startswith("$2") and PASSWORD not in u.password_hash


def _age_refresh_tokens(db, seconds=60):
    """Make every stored refresh token look `seconds` older (so the benign-race grace window has elapsed)."""
    from datetime import timedelta
    from app.models import RefreshToken
    for t in db.query(RefreshToken).all():
        t.created_at = t.created_at - timedelta(seconds=seconds)
    db.commit()


def test_refresh_rotation_logout_and_reuse_detection(client, db):
    make_user(db, "r@example.com")
    client.post("/api/auth/login", json={"email": "r@example.com", "password": PASSWORD})
    old_cookie = client.cookies.get("pharmd_refresh")
    assert old_cookie
    r2 = client.post("/api/auth/refresh")
    assert r2.status_code == 200 and r2.json()["access_token"]
    new_cookie = client.cookies.get("pharmd_refresh")
    assert new_cookie != old_cookie
    _age_refresh_tokens(db)  # grace window over: replaying the rotated (old) token is treated as theft
    client.cookies.set("pharmd_refresh", old_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401
    client.cookies.set("pharmd_refresh", new_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401  # whole family revoked


def test_refresh_concurrent_race_within_grace_is_tolerated(client, db):
    """Two tabs / a reload during an in-flight refresh present the same cookie within seconds: not theft."""
    make_user(db, "race@example.com")
    client.post("/api/auth/login", json={"email": "race@example.com", "password": PASSWORD})
    first = client.cookies.get("pharmd_refresh")
    assert client.post("/api/auth/refresh").status_code == 200
    client.cookies.set("pharmd_refresh", first, path="/api/auth")  # same cookie replayed immediately
    assert client.post("/api/auth/refresh").status_code == 200


def test_logout_revokes_session(client, db):
    make_user(db, "l@example.com")
    client.post("/api/auth/login", json={"email": "l@example.com", "password": PASSWORD})
    assert client.post("/api/auth/logout").status_code == 200
    assert client.post("/api/auth/refresh").status_code == 401


def test_password_reset_flow(client, db):
    make_user(db, "p@example.com")
    assert client.post("/api/auth/forgot-password", json={"email": "p@example.com"}).status_code == 200
    # unknown email gets same response
    assert client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"}).status_code == 200
    tok = last_mail_token(db, "p@example.com", "token")
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "weak"}).status_code == 422
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "NewStr0ngPass1"}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "NewStr0ngPass2"}).status_code == 400  # single use
    assert client.post("/api/auth/login", json={"email": "p@example.com", "password": PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "p@example.com", "password": "NewStr0ngPass1"}).status_code == 200


def test_reset_token_expired(client, db):
    from datetime import timedelta
    from app.models import EmailToken, utcnow
    make_user(db, "e@example.com")
    client.post("/api/auth/forgot-password", json={"email": "e@example.com"})
    tok = last_mail_token(db, "e@example.com", "token")
    for t in db.scalars(select(EmailToken)):
        t.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "NewStr0ngPass1"}).status_code == 400


def test_change_password(client, db):
    make_user(db, "c@example.com")
    h = login(client, "c@example.com")
    assert client.post("/api/auth/change-password", headers=h, json={"current_password": "Wrong12345", "new_password": "NewStr0ngPass1"}).status_code == 400
    assert client.post("/api/auth/change-password", headers=h, json={"current_password": PASSWORD, "new_password": "NewStr0ngPass1"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "c@example.com", "password": "NewStr0ngPass1"}).status_code == 200


def test_unauthenticated_and_bad_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_student_cannot_self_promote_or_use_admin_api(client, student, db):
    u, h = student
    assert client.get("/api/admin/users", headers=h).status_code == 403
    assert client.patch("/api/auth/me", headers=h, json={"role": "admin", "full_name": "Hacker Man"}).status_code == 200
    assert db.get(User, u.id).role == "student"  # extra field ignored
    for path in ("/api/admin/stats", "/api/admin/payments", "/api/admin/audit-logs", "/api/admin/paystack/status"):
        assert client.get(path, headers=h).status_code == 403
    assert client.get("/api/admin/stats").status_code == 401


def test_forged_token_role_claim_not_trusted(client, student, db):
    import jwt
    from app.config import get_settings
    u, _ = student
    forged = jwt.encode({"sub": u.id, "role": "admin", "typ": "access", "exp": 9999999999}, get_settings().jwt_secret, algorithm="HS256")
    assert client.get("/api/admin/users", headers={"Authorization": "Bearer " + forged}).status_code == 403  # role read from DB


def test_token_signed_with_wrong_key_rejected(client, student):
    import jwt
    u, _ = student
    bad = jwt.encode({"sub": u.id, "typ": "access", "exp": 9999999999}, "another-secret-" + "y" * 40, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + bad}).status_code == 401


def test_admin_bootstrap_requires_setup_token(client, db):
    body = {"email": "root@example.com", "password": PASSWORD, "full_name": "Root Admin"}
    assert client.post("/api/auth/setup-first-admin", json=body).status_code == 403
    assert client.post("/api/auth/setup-first-admin", json=body, headers={"X-Setup-Token": "wrong"}).status_code == 403
    assert client.post("/api/auth/setup-first-admin", json=body, headers={"X-Setup-Token": "setup-token-for-tests-0123456789"}).status_code == 200
    assert db.scalar(select(User).where(User.email == "root@example.com")).role == "admin"
    # only works once
    body["email"] = "root2@example.com"
    assert client.post("/api/auth/setup-first-admin", json=body, headers={"X-Setup-Token": "setup-token-for-tests-0123456789"}).status_code == 409


def test_admin_invitation_flow(client, admin, db):
    _, h = admin
    assert client.post("/api/admin/invitations", headers=h, json={"email": "newadmin@example.com"}).status_code == 200
    tok = last_mail_token(db, "newadmin@example.com", "token")
    r = client.post("/api/auth/accept-invite", json={"token": tok, "password": PASSWORD, "full_name": "New Admin"})
    assert r.status_code == 200
    h2 = login(client, "newadmin@example.com")
    assert client.get("/api/admin/stats", headers=h2).status_code == 200
    assert client.post("/api/auth/accept-invite", json={"token": tok, "password": PASSWORD, "full_name": "New Admin"}).status_code == 400
