import io
from sqlalchemy import select
from app.models import AuditLog, User, Payment, Subscription, SupportTicket
from app.services import ratelimit
from conftest import make_user, login, expire_trial, PASSWORD


def test_admin_user_management(client, admin, student, db):
    a, ha = admin
    u, hs = student
    users = client.get("/api/admin/users", headers=ha).json()
    assert users["total"] == 2
    assert client.get("/api/admin/users?q=student", headers=ha).json()["total"] == 1
    d = client.get(f"/api/admin/users/{u.id}", headers=ha).json()
    assert d["subscription"]["state"] == "trial_active" and d["trial"]["started_at"] and d["role"] == "student"
    # suspend
    assert client.patch(f"/api/admin/users/{u.id}", headers=ha, json={"status": "suspended", "suspension_reason": "abuse"}).status_code == 200
    assert client.get("/api/subscription", headers=hs).json()["access"]["state"] == "suspended"
    assert client.get("/api/calculators", headers=hs).status_code == 402
    client.patch(f"/api/admin/users/{u.id}", headers=ha, json={"status": "active"})
    assert client.get("/api/calculators", headers=hs).status_code == 200
    # cannot escalate role via admin PATCH, nor suspend self
    client.patch(f"/api/admin/users/{u.id}", headers=ha, json={"role": "admin"})
    assert db.get(User, u.id).role == "student"
    assert client.patch(f"/api/admin/users/{a.id}", headers=ha, json={"status": "suspended"}).status_code == 400
    assert client.patch(f"/api/admin/users/{u.id}", headers=ha, json={"status": "weird"}).status_code == 422
    assert client.get("/api/admin/users/nope", headers=ha).status_code == 404


def test_admin_grant_subscription_audited(client, admin, student, db):
    a, ha = admin
    u, hs = student
    expire_trial(db, u)
    assert client.get("/api/calculators", headers=hs).status_code == 402
    r = client.post(f"/api/admin/users/{u.id}/grant-subscription", headers=ha, json={"days": 30, "reason": "scholarship"})
    assert r.status_code == 200
    assert client.get("/api/calculators", headers=hs).status_code == 200
    log = db.scalar(select(AuditLog).where(AuditLog.action == "admin.grant_subscription"))
    assert log.actor_id == a.id and log.meta["reason"] == "scholarship"
    assert client.post(f"/api/admin/users/{u.id}/grant-subscription", headers=ha, json={"days": 30}).status_code == 422


def test_audit_log_records_admin_actions_and_is_admin_only(client, admin, student, seeded, db):
    a, ha = admin
    _, hs = student
    rid = client.get("/api/admin/rotations", headers=ha).json()[0]["id"]
    client.post("/api/admin/topics", headers=ha, json={"rotation_id": rid, "specialty": "Cardiology", "title": "Audit me", "content": {}})
    client.post("/api/admin/announcements", headers=ha, json={"title": "Hello", "body": "World"})
    logs = client.get("/api/admin/audit-logs", headers=ha).json()
    actions = {l["action"] for l in logs}
    assert {"topic.create", "announcement.create", "auth.login"} <= actions
    assert all(l["created_at"] for l in logs)
    assert client.get("/api/admin/audit-logs?action=topic", headers=ha).json()[0]["action"].startswith("topic")
    assert client.get("/api/admin/audit-logs", headers=hs).status_code == 403
    # failed logins are logged too
    client.post("/api/auth/login", json={"email": "admin@example.com", "password": "Wrong123456"})
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_failed"))


def test_admin_rotation_management(client, admin, student, seeded):
    _, ha = admin
    _, hs = student
    r = client.post("/api/admin/rotations", headers=ha, json={"name": "Oncology Elective", "description": "d", "position": 9})
    assert r.status_code == 201
    assert client.post("/api/admin/rotations", headers=ha, json={"name": "Oncology Elective"}).status_code == 409
    assert "oncology-elective" in [x["slug"] for x in client.get("/api/rotations", headers=hs).json()]
    client.put(f"/api/admin/rotations/{r.json()['id']}", headers=ha, json={"name": "Oncology Elective", "published": False})
    assert "oncology-elective" not in [x["slug"] for x in client.get("/api/rotations", headers=hs).json()]


def test_admin_guideline_management_and_upload(client, admin, student, db):
    _, ha = admin
    _, hs = student
    g = {"title": "Test Guideline", "organisation": "WHO", "category": "Test", "published_on": "2025", "version_info": "v1", "source_url": "https://who.int/x"}
    gid = client.post("/api/admin/guidelines", headers=ha, json=g).json()["id"]
    assert client.post("/api/admin/guidelines", headers=ha, json={**g, "source_url": "javascript:alert(1)"}).status_code == 422
    client.put(f"/api/admin/guidelines/{gid}", headers=ha, json={**g, "version_info": "v2", "published_on": "2026"})
    got = [x for x in client.get("/api/guidelines", headers=hs).json() if x["id"] == gid][0]
    assert got["version_info"] == "v2" and len(got["update_history"]) == 1
    pdf = b"%PDF-1.4 test"
    assert client.post(f"/api/admin/guidelines/{gid}/upload", headers=ha, data={"licence_confirmed": "false"}, files={"file": ("g.pdf", pdf, "application/pdf")}).status_code == 422
    r = client.post(f"/api/admin/guidelines/{gid}/upload", headers=ha, data={"licence_confirmed": "true"}, files={"file": ("g.pdf", pdf, "application/pdf")})
    assert r.status_code == 201
    got = [x for x in client.get("/api/guidelines", headers=hs).json() if x["id"] == gid][0]
    assert got["file_id"] and client.get(f"/api/files/{got['file_id']}", headers=hs).content == pdf


def test_support_tickets(client, admin, student):
    _, ha = admin
    _, hs = student
    r = client.post("/api/support", headers=hs, json={"subject": "Payment help", "message": "I paid but <script>alert(1)</script> nothing"})
    assert r.status_code == 201
    t = client.get("/api/admin/support", headers=ha).json()[0]
    assert "<script>" not in t["message"]
    client.post(f"/api/admin/support/{t['id']}/reply", headers=ha, json={"reply": "We are on it"})
    mine = client.get("/api/support", headers=hs).json()[0]
    assert mine["status"] == "answered" and mine["admin_reply"] == "We are on it"


def test_admin_analytics_and_progress(client, admin, student, seeded):
    _, ha = admin
    _, hs = student
    client.get("/api/topics/hypertension", headers=hs)
    client.get("/api/topics/hypertension/pdf", headers=hs)
    an = client.get("/api/admin/analytics", headers=ha).json()
    assert an["top_topics"][0]["title"] == "Hypertension" and an["top_downloads"][0]["downloads"] == 1
    pr = client.get("/api/admin/progress", headers=ha).json()
    assert pr[0]["topics_studied"] == 1
    st = client.get("/api/admin/stats", headers=ha).json()
    assert st["trial_users"] == 1 and st["students"] == 1 and st["downloads"] == 1


# ------------------------------------------------------------------ security
def test_security_headers_and_error_shape(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["database"] == "ok"
    for h in ("x-content-type-options", "x-frame-options", "referrer-policy", "x-request-id"):
        assert h in r.headers
    assert r.headers["cache-control"] == "no-store"
    r = client.post("/api/auth/login", json={"email": "bad"})
    assert r.status_code == 422 and r.json()["detail"] == "Validation failed" and r.json()["errors"][0]["field"]


def test_docs_disabled_in_production(monkeypatch):
    from app.config import get_settings
    from app.main import create_app
    from fastapi.testclient import TestClient
    monkeypatch.setattr(get_settings(), "env", "production")
    c = TestClient(create_app())
    assert c.get("/api/docs").status_code == 404 and c.get("/api/openapi.json").status_code == 404
    assert "strict-transport-security" in c.get("/api/health").headers


def test_rate_limiting_login(client, db, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset()
    make_user(db, "rl@example.com")
    codes = [client.post("/api/auth/login", json={"email": "rl@example.com", "password": "Wrong123456"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]


def test_rate_limit_register_and_forgot(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset()
    codes = [client.post("/api/auth/forgot-password", json={"email": f"x{i}@example.com"}).status_code for i in range(7)]
    assert codes[-1] == 429 and codes[0] == 200


def test_sql_injection_and_xss_payloads_are_inert(client, student, admin, seeded, db):
    _, hs = student
    _, ha = admin
    for q in ["' OR 1=1 --", "'; DROP TABLE users; --", "%' OR '1'='1", "<script>alert(1)</script>"]:
        assert client.get("/api/search", params={"q": q}, headers=hs).status_code in (200, 422)
        assert client.get("/api/drugs", params={"q": q}, headers=hs).status_code == 200
    assert db.scalar(select(User).limit(1)) is not None
    r = client.post("/api/admin/announcements", headers=ha, json={"title": "<img src=x onerror=alert(1)>Hi", "body": "<script>x</script>ok"})
    a = client.get("/api/announcements", headers=hs).json()[0]
    assert "<" not in a["title"] and "<" not in a["body"]


def test_path_traversal_blocked_in_storage(seeded):
    from fastapi import HTTPException
    import pytest
    from app.services import storage
    for key in ("../../etc/passwd", "/etc/passwd", "..%2f..%2fetc/passwd"):
        with pytest.raises(HTTPException):
            storage.read_bytes(key)


def test_cors_only_allowed_origin(client):
    r = client.options("/api/auth/login", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    r = client.options("/api/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_login_does_not_reveal_which_field_was_wrong(client, db):
    make_user(db, "who@example.com")
    a = client.post("/api/auth/login", json={"email": "who@example.com", "password": "Wrong123456"})
    b = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "Wrong123456"})
    assert a.json() == b.json() and a.status_code == b.status_code == 401


def test_admin_cannot_be_created_via_register(client, db):
    client.post("/api/auth/register", json={"email": "sneaky@example.com", "password": PASSWORD, "full_name": "Sneaky", "role": "admin"})
    assert db.scalar(select(User).where(User.email == "sneaky@example.com")).role == "student"
