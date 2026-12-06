import json
import threading
from datetime import timedelta
from sqlalchemy import select, func
from app.models import Payment, Subscription, User, WebhookEvent, AuditLog, utcnow
from app.services import paystack as ps
from app.services.subscription import compute_access
from app.db import session_factory
from conftest import make_user, login, expire_trial, sign


def init(client, h):
    r = client.post("/api/payments/initialize", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def webhook(client, ref, event="charge.success", sig=None, extra=None):
    body = json.dumps({"event": event, "data": {"reference": ref, **(extra or {})}}).encode()
    return client.post("/api/paystack/webhook", content=body, headers={"x-paystack-signature": sig if sig is not None else sign(body), "content-type": "application/json"}), body


def test_initialize_amount_currency_reference_and_callback(client, student, fake_ps, db):
    u, h = student
    out = init(client, h)
    assert out["amount"] == 7990 and out["currency"] == "GHS"
    assert out["authorization_url"].startswith("https://checkout.paystack.com/")
    call = fake_ps.init_calls[0]
    assert call["amount"] == 7990  # pesewas: GH₵79.90 × 100
    assert call["email"] == "student@example.com"
    assert call["callback_url"] == "http://testserver/api/payments/callback"
    assert call["metadata"]["user_id"] == u.id
    pay = db.scalar(select(Payment))
    assert pay.reference == out["reference"] and pay.status == "pending" and pay.currency == "GHS" and pay.amount == 7990


def test_client_cannot_choose_amount(client, student, fake_ps):
    _, h = student
    client.post("/api/payments/initialize", headers=h, json={"amount": 1, "currency": "USD"})
    assert fake_ps.init_calls[0]["amount"] == 7990


def test_references_unique(client, student, fake_ps):
    _, h = student
    refs = {init(client, h)["reference"] for _ in range(5)}
    assert len(refs) == 5 and all(r.startswith("PHM-") for r in refs)


def test_initialize_requires_auth_and_verified_email(client, db, fake_ps):
    assert client.post("/api/payments/initialize").status_code == 401
    make_user(db, "unv@example.com", verified=False)
    h = login(client, "unv@example.com")
    assert client.post("/api/payments/initialize", headers=h).status_code == 403


def test_paystack_api_down_at_initialize(client, student, fake_ps, db):
    _, h = student

    def boom(**kw):
        raise ps.PaystackError("network error")
    fake_ps.initialize = boom
    r = client.post("/api/payments/initialize", headers=h)
    assert r.status_code == 502
    assert db.scalar(select(Payment)).status == "failed"
    assert "sk_test" not in r.text


def test_successful_payment_via_callback_activates_30_days(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    r = client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"http://localhost:5173/payment/confirm?reference={ref}"
    db.expire_all()
    pay = db.scalar(select(Payment))
    assert pay.status == "success" and pay.fulfilled and pay.receipt_number and pay.paid_at
    sub = db.scalar(select(Subscription))
    assert sub.ends_at - sub.starts_at == timedelta(days=30)
    a = compute_access(db, db.get(User, u.id))
    assert a["state"] == "paid_active" and a["has_access"]
    assert client.get("/api/drugs", headers=h).status_code == 200


def test_frontend_success_claim_is_not_trusted(client, student, fake_ps, db):
    """Callback hit with a reference that Paystack says is still unpaid must not activate anything."""
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    client.get(f"/api/payments/callback?reference={ref}&status=success&trxref={ref}", follow_redirects=False)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "pending"
    assert db.scalar(select(func.count(Subscription.id))) == 0
    assert client.get("/api/drugs", headers=h).status_code == 402
    # the access state is pending, not active
    assert client.get("/api/subscription", headers=h).json()["access"]["state"] == "payment_pending"


def test_invalid_reference(client, student, fake_ps, db):
    _, h = student
    r = client.get("/api/payments/callback?reference=NOPE-123", follow_redirects=False)
    assert r.status_code == 303  # unknown refs are ignored, no 500
    assert client.get("/api/payments/NOPE-123", headers=h).status_code == 404
    assert db.scalar(select(func.count(Subscription.id))) == 0
    r = client.get("/api/payments/callback", follow_redirects=False)
    assert "error=invalid_reference" in r.headers["location"]
    assert ps.fulfil_payment(db, "DOES-NOT-EXIST") is None


def test_failed_payment(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref, status="failed")
    client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "failed"
    assert db.scalar(select(func.count(Subscription.id))) == 0
    assert client.get("/api/subscription", headers=h).json()["access"]["state"] == "payment_failed"
    assert client.get("/api/payments/" + ref + "/receipt", headers=h).status_code == 409
    # user can retry with a new payment
    ref2 = init(client, h)["reference"]
    assert ref2 != ref


def test_abandoned_checkout_stays_pending_then_abandoned_but_late_payment_still_honoured(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    ps.fulfil_payment(db, ref)  # Paystack says "abandoned" for an unpaid, freshly initialised checkout
    db.expire_all()
    assert db.scalar(select(Payment)).status == "pending"
    p = db.scalar(select(Payment))
    p.created_at = utcnow() - timedelta(hours=30)
    db.commit()
    ps.fulfil_payment(db, ref)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "abandoned"
    # the student pays later on the same checkout page: the payment is still recognised
    fake_ps.complete(ref)
    ps.fulfil_payment(db, ref)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "success"
    assert db.scalar(select(func.count(Subscription.id))) == 1


def test_pending_payment_stays_pending(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.tx[ref]["status"] = "pending"
    client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "pending"


def test_amount_mismatch_flagged_not_activated(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref, amount=100)  # paid GH₵1.00 instead of 79.90
    client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    db.expire_all()
    p = db.scalar(select(Payment))
    assert p.status == "flagged" and "amount mismatch" in p.gateway_response
    assert db.scalar(select(func.count(Subscription.id))) == 0
    assert db.scalar(select(AuditLog).where(AuditLog.action == "payment.flagged"))


def test_currency_mismatch_flagged(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref, currency="NGN")
    ps.fulfil_payment(db, ref)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "flagged"


def test_customer_mismatch_flagged(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref, email="someone.else@example.com")
    ps.fulfil_payment(db, ref)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "flagged"


def test_metadata_user_mismatch_flagged(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref, user_id="someone-else")
    ps.fulfil_payment(db, ref)
    db.expire_all()
    assert db.scalar(select(Payment)).status == "flagged"


def test_webhook_invalid_signature_rejected(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    r, _ = webhook(client, ref, sig="deadbeef" * 16)
    assert r.status_code == 401
    r, _ = webhook(client, ref, sig="")
    assert r.status_code == 401
    wrong, _ = webhook(client, ref, sig=sign(b"{}", secret="sk_test_other"))
    assert wrong.status_code == 401
    db.expire_all()
    assert db.scalar(select(Payment)).status == "pending"
    assert db.scalar(select(func.count(WebhookEvent.id))) == 0


def test_webhook_valid_signature_activates(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    r, _ = webhook(client, ref)
    assert r.status_code == 200
    db.expire_all()
    assert db.scalar(select(Payment)).status == "success"
    assert compute_access(db, db.get(User, u.id))["state"] == "paid_active"


def test_webhook_payload_alone_is_not_proof(client, student, fake_ps, db):
    """A correctly signed webhook claiming success is still re-verified with Paystack."""
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]  # Paystack-side status stays unpaid
    r, _ = webhook(client, ref, extra={"status": "success", "amount": 7990})
    assert r.status_code == 200
    db.expire_all()
    assert db.scalar(select(Payment)).status == "pending"
    assert db.scalar(select(func.count(Subscription.id))) == 0


def test_duplicate_webhook_idempotent(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    r1, body = webhook(client, ref)
    r2 = client.post("/api/paystack/webhook", content=body, headers={"x-paystack-signature": sign(body)})
    assert r1.json()["status"] == "ok" and r2.json()["status"] == "duplicate"
    # same reference but a different body (Paystack retry with new fields) is also harmless
    webhook(client, ref, extra={"retry": 2})
    db.expire_all()
    assert db.scalar(select(func.count(Subscription.id))) == 1


def test_callback_then_delayed_webhook_no_double_grant(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)  # repeated callback
    webhook(client, ref)  # delayed webhook
    db.expire_all()
    subs = db.scalars(select(Subscription)).all()
    assert len(subs) == 1
    assert subs[0].ends_at - subs[0].starts_at == timedelta(days=30)


def test_webhook_before_callback(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    webhook(client, ref)
    client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    db.expire_all()
    assert db.scalar(select(func.count(Subscription.id))) == 1


def test_network_interruption_then_recovery(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    fake_ps.fail_network = True
    r = client.get(f"/api/payments/callback?reference={ref}", follow_redirects=False)
    assert r.status_code == 303  # user is still redirected gracefully
    db.expire_all()
    p = db.scalar(select(Payment))
    assert p.status == "pending" and "network" in p.last_verify_error
    fake_ps.fail_network = False
    # status poll from the confirmation page recovers the payment
    r = client.get(f"/api/payments/{ref}", headers=h)
    assert r.json()["status"] == "success" and r.json()["subscription"]["state"] == "paid_active"


def test_reconcile_job_recovers_lost_callbacks(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    p = db.scalar(select(Payment))
    p.created_at = utcnow() - timedelta(minutes=10)
    db.commit()
    assert ps.reconcile_pending(db, older_than_minutes=2) == 1
    db.expire_all()
    assert db.scalar(select(Payment)).status == "success"


def test_concurrent_fulfilment_grants_once(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    fake_ps.complete(ref)
    errors = []

    def work():
        s = session_factory()()
        try:
            ps.fulfil_payment(s, ref, "race")
        except Exception as e:  # noqa
            errors.append(e)
        finally:
            s.close()
    ts = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    db.expire_all()
    assert db.scalar(select(func.count(Subscription.id))) == 1


def test_renewal_extends_from_current_end(client, student, fake_ps, db):
    u, h = student
    expire_trial(db, u)
    ref1 = init(client, h)["reference"]
    fake_ps.complete(ref1)
    ps.fulfil_payment(db, ref1)
    ref2 = init(client, h)["reference"]
    fake_ps.complete(ref2)
    ps.fulfil_payment(db, ref2)
    db.expire_all()
    subs = db.scalars(select(Subscription).order_by(Subscription.starts_at)).all()
    assert len(subs) == 2 and subs[1].starts_at == subs[0].ends_at
    assert subs[1].ends_at - subs[0].starts_at == timedelta(days=60)


def test_ledger_history_receipt_and_isolation(client, student, fake_ps, db):
    u, h = student
    ref = init(client, h)["reference"]
    ref_fail = init(client, h)["reference"]
    fake_ps.complete(ref)
    fake_ps.complete(ref_fail, status="failed")
    ps.fulfil_payment(db, ref)
    ps.fulfil_payment(db, ref_fail)
    hist = client.get("/api/payments", headers=h).json()
    assert {p["status"] for p in hist} == {"success", "failed"}
    assert all(p["amount"] == 7990 and p["currency"] == "GHS" for p in hist)
    rc = client.get(f"/api/payments/{ref}/receipt", headers=h)
    assert rc.status_code == 200 and rc.content[:5] == b"%PDF-"
    import io
    from pypdf import PdfReader
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(rc.content)).pages)
    assert ref in text and "79.90" in text and "GHS" in text
    # another student cannot read this payment or receipt
    make_user(db, "other@example.com")
    h2 = login(client, "other@example.com")
    assert client.get(f"/api/payments/{ref}", headers=h2).status_code == 404
    assert client.get(f"/api/payments/{ref}/receipt", headers=h2).status_code == 404
    assert client.get("/api/payments", headers=h2).json() == []


def test_secret_key_never_exposed(client, student, fake_ps):
    _, h = student
    r = client.get("/api/subscription", headers=h)
    assert "sk_test" not in r.text and "unit_test_key" not in r.text.replace("pk_test_unit_test_key_000000", "")
    out = client.post("/api/payments/initialize", headers=h)
    assert "sk_test" not in out.text


def test_admin_paystack_status_and_stats(client, admin, student, fake_ps, db):
    _, ha = admin
    u, hs = student
    ref = init(client, hs)["reference"]
    fake_ps.complete(ref)
    ps.fulfil_payment(db, ref)
    ref2 = init(client, hs)["reference"]
    st = client.get("/api/admin/paystack/status?live_check=true", headers=ha).json()
    assert st["mode"] == "test" and st["secret_key_configured"] and st["secret_key_prefix_ok"] and st["connectivity"] == "ok"
    assert st["live_payments_verified"] is False and st["webhook_url"].endswith("/api/paystack/webhook")
    assert "sk_test" not in json.dumps(st)
    s = client.get("/api/admin/stats", headers=ha).json()
    assert s["payments"]["total"] == 2 and s["payments"]["successful"] == 1 and s["payments"]["pending"] == 1
    assert s["revenue_pesewas"] == 7990 and s["revenue_display"] == "GH₵79.90" and s["active_subscribers"] == 1
    pays = client.get("/api/admin/payments?status=success", headers=ha).json()
    assert len(pays) == 1 and pays[0]["reference"] == ref


def test_config_rejects_mode_key_mismatch():
    from app.config import Settings
    s = Settings()
    s.paystack_mode, s.paystack_secret_key, s.jwt_secret = "live", "sk_test_abc", "x" * 40
    assert any("sk_live_" in p for p in s.validate())
    s.paystack_mode, s.paystack_secret_key = "test", "sk_live_abc"
    assert any("sk_test_" in p for p in s.validate())
    s.env, s.paystack_mode, s.paystack_secret_key = "production", "test", "sk_test_x"
    assert any("TEST mode" in p for p in s.validate())


def test_webhook_signature_function():
    body = b'{"event":"charge.success"}'
    assert ps.verify_webhook_signature(body, sign(body))
    assert not ps.verify_webhook_signature(body, sign(b"other"))
    assert not ps.verify_webhook_signature(body, None)
    assert ps.verify_webhook_signature(body, sign(body).upper())
