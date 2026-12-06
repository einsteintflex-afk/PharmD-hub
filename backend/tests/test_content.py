import io
from pypdf import PdfReader
from sqlalchemy import select
from app.models import Topic, TopicVersion, FileAsset, DownloadLog, Rotation, TopicProgress, Bookmark
from conftest import make_user, login, expire_trial


def rot_id(db, slug="internal-medicine"):
    return db.scalar(select(Rotation).where(Rotation.slug == slug)).id


def test_seed_populates_seven_rotations_with_catalogue(client, student, seeded, db):
    _, h = student
    rots = client.get("/api/rotations", headers=h).json()
    assert [r["slug"] for r in rots] == ["internal-medicine", "obstetrics-gynaecology", "child-health", "accident-emergency", "surgery", "ambulatory-care", "mental-health"]
    assert all(r["topic_count"] >= 20 for r in rots)
    assert sum(r["complete_topics"] for r in rots) >= 7
    # every required disease named in the brief exists somewhere in the catalogue
    titles = {t.title.lower() for t in db.scalars(select(Topic))}
    for needed in ["hypertension", "heart failure with reduced ejection fraction", "ischaemic stroke", "asthma", "chronic obstructive pulmonary disease",
                   "pulmonary tuberculosis", "chronic kidney disease", "acute kidney injury", "uncomplicated malaria", "hiv infection and antiretroviral therapy",
                   "viral hepatitis b", "peptic ulcer disease", "postpartum haemorrhage", "anaphylaxis", "neonatal sepsis", "major depressive disorder", "schizophrenia"]:
        assert any(needed in t for t in titles), needed


def test_seed_is_idempotent(db, seeded):
    from app.seed.loader import seed_all
    again = seed_all(db)
    assert all(v == 0 for v in again.values())


def test_complete_topic_has_all_28_sections(client, student, seeded):
    _, h = student
    from app.services.sections import SECTION_KEYS
    t = client.get("/api/topics/hypertension", headers=h).json()
    assert t["content_level"] == "complete" and all(t["content"].get(k) for k in SECTION_KEYS)
    assert t["content"]["pharmacological"]["algorithm"]["nodes"]
    assert t["rotation"]["slug"] == "internal-medicine"


def test_outline_topic_has_no_fabricated_body(client, student, seeded):
    _, h = student
    t = client.get("/api/topics/chronic-kidney-disease", headers=h).json()
    assert t["content_level"] == "outline" and t["content"] == {} and t["summary"] == ""


def test_topic_listing_filter_and_progress(client, student, seeded):
    _, h = student
    r = client.get("/api/rotations/internal-medicine?specialty=Cardiology", headers=h).json()
    assert r["topics"] and all(t["specialty"] == "Cardiology" for t in r["topics"])
    assert "Cardiology" in r["specialties"]
    r = client.get("/api/rotations/internal-medicine?q=diabetes", headers=h).json()
    assert any("diabetes" in t["title"].lower() for t in r["topics"])
    assert client.put("/api/topics/hypertension/progress", headers=h, json={"completed": True, "sections_read": ["definition", "bogus"]}).status_code == 200
    d = client.get("/api/dashboard", headers=h).json()
    assert d["stats"]["topics_completed"] == 1 and d["recent_topics"][0]["slug"] == "hypertension"
    assert d["access"]["state"] == "trial_active" and d["rotation_progress"][0]["completed"] == 1


def test_bookmarks(client, student, seeded, db):
    u, h = student
    tid = db.scalar(select(Topic).where(Topic.slug == "hypertension")).id
    assert client.put("/api/bookmarks", headers=h, json={"kind": "topic", "ref_id": tid}).status_code == 200
    client.put("/api/bookmarks", headers=h, json={"kind": "topic", "ref_id": tid})  # idempotent
    assert len(client.get("/api/bookmarks", headers=h).json()) == 1
    assert client.get("/api/topics/hypertension", headers=h).json()["bookmarked"] is True
    assert client.put("/api/bookmarks", headers=h, json={"kind": "topic", "ref_id": "nope"}).status_code == 404
    client.delete(f"/api/bookmarks?kind=topic&ref_id={tid}", headers=h)
    assert client.get("/api/bookmarks", headers=h).json() == []


def test_admin_topic_create_edit_publish_version(client, admin, student, seeded, db):
    _, ha = admin
    _, hs = student
    rid = rot_id(db)
    body = {"rotation_id": rid, "specialty": "Cardiology", "title": "Test Topic <b>X</b>", "summary": "s", "content": {"definition": "Def one"}}
    r = client.post("/api/admin/topics", headers=ha, json=body)
    assert r.status_code == 201
    tid, slug = r.json()["id"], r.json()["slug"]
    assert "<b>" not in db.get(Topic, tid).title  # sanitised
    # draft is invisible to students
    assert client.get(f"/api/topics/{slug}", headers=hs).status_code == 404
    assert client.post(f"/api/admin/topics/{tid}/publish", headers=ha).json()["status"] == "published"
    assert client.get(f"/api/topics/{slug}", headers=hs).status_code == 200
    # edit creates version 2 and keeps history
    body["content"] = {"definition": "Def two", "classification": "Types"}
    assert client.put(f"/api/admin/topics/{tid}", headers=ha, json=body).json()["version"] == 2
    assert client.get(f"/api/topics/{slug}", headers=hs).json()["content"]["definition"] == "Def two"
    vs = client.get(f"/api/admin/topics/{tid}/versions", headers=ha).json()
    assert [v["version"] for v in vs] == [2, 1]
    assert client.post(f"/api/admin/topics/{tid}/restore/1", headers=ha).json()["version"] == 3
    assert client.get(f"/api/topics/{slug}", headers=hs).json()["content"] == {"definition": "Def one"}
    # unpublish
    client.post(f"/api/admin/topics/{tid}/publish?publish=false", headers=ha)
    assert client.get(f"/api/topics/{slug}", headers=hs).status_code == 404
    # validation
    bad = dict(body, content={"unknown_section": "x"})
    assert client.put(f"/api/admin/topics/{tid}", headers=ha, json=bad).status_code == 422
    bad = dict(body, content={"algorithms": [{"title": "t", "nodes": [{"nope": 1}]}]})
    assert client.put(f"/api/admin/topics/{tid}", headers=ha, json=bad).status_code == 422
    assert client.post("/api/admin/topics", headers=ha, json=dict(body, rotation_id="nope")).status_code == 422


def test_students_cannot_manage_content(client, student, seeded):
    _, h = student
    assert client.post("/api/admin/topics", headers=h, json={}).status_code == 403
    assert client.post("/api/admin/questions", headers=h, json={}).status_code == 403


def test_generated_pdf_download_preview_and_tracking(client, student, admin, seeded, db):
    _, hs = student
    _, ha = admin
    r = client.get("/api/topics/hypertension/pdf", headers=hs)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
    assert "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "private, no-store"
    reader = PdfReader(io.BytesIO(r.content))
    assert len(reader.pages) >= 8
    text = "\n".join(p.extract_text() for p in reader.pages)
    for must in ["Hypertension", "Contents", "Clinical pearls", "Stepwise drug treatment of uncomplicated hypertension", "Step 2: CCB", "References", "Page "]:
        assert must in text, must
    pv = client.get("/api/topics/hypertension/pdf?preview=true", headers=hs)
    assert "inline" in pv.headers["content-disposition"]
    assert db.scalar(select(DownloadLog).where(DownloadLog.action == "preview"))
    assert len(db.scalars(select(DownloadLog)).all()) == 2
    assert client.get("/api/topics/chronic-kidney-disease/pdf", headers=hs).status_code == 404  # outline: no PDF fabricated
    # admin regenerates -> version 2, current flag moves
    tid = db.scalar(select(Topic).where(Topic.slug == "hypertension")).id
    assert client.post(f"/api/admin/topics/{tid}/generate-pdf", headers=ha).json()["version"] == 2
    files = client.get(f"/api/admin/topics/{tid}/files", headers=ha).json()
    assert sorted((f["version"], f["current"]) for f in files) == [(1, False), (2, True)]
    assert sum(f["downloads"] for f in files) == 2


def test_admin_pdf_upload_and_validation(client, admin, student, seeded, db):
    _, ha = admin
    _, hs = student
    tid = db.scalar(select(Topic).where(Topic.slug == "hypertension")).id
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    r = client.post(f"/api/admin/topics/{tid}/upload-pdf", headers=ha, files={"file": ("../../evil.pdf", pdf, "application/pdf")})
    assert r.status_code == 201 and r.json()["version"] == 1
    got = client.get("/api/topics/hypertension/pdf", headers=hs)
    assert got.content == pdf
    assert ".." not in got.headers["content-disposition"] and "/" not in got.headers["content-disposition"].split("filename=")[1]
    # not a pdf / spoofed content type
    r = client.post(f"/api/admin/topics/{tid}/upload-pdf", headers=ha, files={"file": ("a.pdf", b"<html>x</html>", "application/pdf")})
    assert r.status_code == 415
    r = client.post(f"/api/admin/topics/{tid}/upload-pdf", headers=ha, files={"file": ("a.pdf", b"", "application/pdf")})
    assert r.status_code == 400
    # students cannot upload
    assert client.post(f"/api/admin/topics/{tid}/upload-pdf", headers=hs, files={"file": ("a.pdf", pdf, "application/pdf")}).status_code == 403


def test_upload_size_limit(client, admin, seeded, db, monkeypatch):
    from app.config import get_settings
    _, ha = admin
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    tid = db.scalar(select(Topic).where(Topic.slug == "hypertension")).id
    big = b"%PDF-1.4\n" + b"0" * (1024 * 1024 + 10)
    assert client.post(f"/api/admin/topics/{tid}/upload-pdf", headers=ha, files={"file": ("a.pdf", big, "application/pdf")}).status_code == 413


def test_file_permissions(client, student, admin, seeded, db):
    _, hs = student
    _, ha = admin
    tid = db.scalar(select(Topic).where(Topic.slug == "hypertension")).id
    client.post(f"/api/admin/topics/{tid}/generate-pdf", headers=ha)
    f = db.scalar(select(FileAsset))
    assert client.get(f"/api/files/{f.id}").status_code == 401                      # anonymous
    assert client.get(f"/api/files/{f.id}", headers=hs).status_code == 200            # trial active
    u2 = make_user(db, "exp@example.com")
    expire_trial(db, u2)
    h2 = login(client, "exp@example.com")
    assert client.get(f"/api/files/{f.id}", headers=h2).status_code == 402            # expired
    assert client.get("/api/files/does-not-exist", headers=hs).status_code == 404
    # storage is never served as static content
    for p in (f"/storage/{f.storage_key}", f"/files/{f.storage_key}", f"/static/{f.storage_key}"):
        assert client.get(p).status_code == 404
    # unpublished topic's files hidden from students
    client.post(f"/api/admin/topics/{tid}/publish?publish=false", headers=ha)
    assert client.get(f"/api/files/{f.id}", headers=hs).status_code == 404
    assert client.get(f"/api/files/{f.id}", headers=ha).status_code == 200


def test_image_upload_and_serve(client, admin, student, seeded):
    _, ha = admin
    _, hs = student
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    r = client.post("/api/admin/images", headers=ha, files={"file": ("fig.png", png, "image/png")})
    assert r.status_code == 201
    assert client.get(r.json()["url"], headers=hs).content == png
    assert client.get(r.json()["url"]).status_code == 401
    assert client.post("/api/admin/images", headers=ha, files={"file": ("x.png", b"GIF89a" + b"0" * 10, "image/png")}).status_code == 415


def test_search_across_content_types(client, student, seeded, db):
    _, h = student
    r = client.get("/api/search?q=warfarin", headers=h).json()
    types = {x["type"] for x in r["results"]}
    assert {"topic", "drug", "interaction", "question"} <= types
    assert not r["premium_hidden"]
    r = client.get("/api/search?q=warfarin&types=drug", headers=h).json()
    assert {x["type"] for x in r["results"]} == {"drug"}
    assert any(x["type"] == "guideline" for x in client.get("/api/search?q=NICE", headers=h).json()["results"])
    assert client.get("/api/search?q=a", headers=h).status_code == 422
    # exact title match ranks first
    first = client.get("/api/search?q=Hypertension&types=topic", headers=h).json()["results"][0]
    assert first["title"] == "Hypertension"
    # rotation filter
    r = client.get("/api/search?q=diabetes&types=topic&rotation=obstetrics-gynaecology", headers=h).json()
    assert all("Obstetrics" in x["subtitle"] for x in r["results"])


def test_search_hides_premium_data_after_expiry(client, student, seeded, db):
    u, h = student
    expire_trial(db, u)
    r = client.get("/api/search?q=warfarin", headers=h).json()
    assert r["premium_hidden"] is True
    assert {x["type"] for x in r["results"]}.isdisjoint({"drug", "interaction", "question", "pdf"})
    assert all(x["locked"] for x in r["results"] if x["type"] == "topic")


def test_sync_idempotent_and_conflict_resolution(client, student, seeded, db):
    u, h = student
    ops = [{"op_id": "op-aaaaaaaa-1", "type": "progress", "topic_slug": "hypertension", "completed": True, "sections_read": ["definition"], "client_ts": "2026-12-06T10:00:00Z"},
           {"op_id": "op-aaaaaaaa-2", "type": "progress", "topic_slug": "hypertension", "completed": False, "client_ts": "2026-12-06T09:00:00Z"},
           {"op_id": "op-aaaaaaaa-3", "type": "progress", "topic_slug": "nope", "completed": True, "client_ts": "2026-12-06T09:00:00Z"}]
    r = client.post("/api/sync", headers=h, json={"ops": ops}).json()["results"]
    assert r["op-aaaaaaaa-1"] == "applied" and r["op-aaaaaaaa-3"] == "not_found"
    # replay: nothing changes, no duplicates
    r2 = client.post("/api/sync", headers=h, json={"ops": ops}).json()["results"]
    assert set(r2.values()) == {"duplicate"}
    p = db.scalar(select(TopicProgress))
    assert p.completed is True  # older op (09:00) did not overwrite newer (10:00)
    # offline bookmark add/remove
    tid = db.scalar(select(Topic).where(Topic.slug == "hypertension")).id
    client.post("/api/sync", headers=h, json={"ops": [{"op_id": "op-bm-add-001", "type": "bookmark_add", "kind": "topic", "ref_id": tid, "client_ts": "2026-12-06T11:00:00Z"}]})
    assert db.scalar(select(Bookmark)) is not None
    client.post("/api/sync", headers=h, json={"ops": [{"op_id": "op-bm-rem-001", "type": "bookmark_remove", "kind": "topic", "ref_id": tid, "client_ts": "2026-12-06T12:00:00Z"}]})
    db.expire_all()
    assert db.scalar(select(Bookmark)) is None
    assert client.post("/api/sync", headers=h, json={"ops": [{"op_id": "x", "type": "evil", "client_ts": "2026-12-06T12:00:00Z"}]}).status_code == 422
    assert client.post("/api/sync", json={"ops": []}).status_code == 401


def test_news_and_guidelines_and_announcements(client, student, admin, seeded, db):
    _, hs = student
    _, ha = admin
    g = client.get("/api/guidelines", headers=hs).json()
    assert len(g) >= 20 and all(x["source_url"].startswith("https://") for x in g)
    assert {"WHO", "NICE", "KDIGO", "ADA", "IDSA", "ACOG", "BNF / NICE", "Ghana Ministry of Health", "Ghana Health Service"} <= {x["organisation"] for x in g}
    assert client.get("/api/guidelines?organisation=KDIGO", headers=hs).json()
    assert client.get("/api/guidelines?q=malaria", headers=hs).json()
    assert "WHO" in client.get("/api/guidelines/facets", headers=hs).json()["organisations"]
    # news starts empty: nothing is invented
    assert client.get("/api/news", headers=hs).json() == []
    n = {"title": "Real article title", "url": "https://example.org/a1", "source_name": "Example Source", "published_at": "2026-11-30T08:00:00Z", "category": "who"}
    assert client.post("/api/admin/news", headers=ha, json=n).status_code == 201
    assert client.post("/api/admin/news", headers=ha, json=n).status_code == 409
    assert client.post("/api/admin/news", headers=ha, json={**n, "url": "javascript:alert(1)"}).status_code == 422
    items = client.get("/api/news", headers=hs).json()
    assert len(items) == 1 and items[0]["published_at"].startswith("2026-11-30")
    client.post("/api/admin/announcements", headers=ha, json={"title": "Maintenance", "body": "Tonight at 10pm"})
    assert client.get("/api/announcements", headers=hs).json()[0]["title"] == "Maintenance"
