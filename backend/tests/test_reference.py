from sqlalchemy import select
from app.models import Drug, Interaction, NewsItem, NewsSource
from app.services.news import parse_feed, fetch_source, refresh_all

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>
<item><title>Real item one</title><link>https://example.org/one</link><description>&lt;p&gt;Summary &lt;b&gt;one&lt;/b&gt;&lt;/p&gt;</description><pubDate>Tue, 03 Nov 2026 09:30:00 GMT</pubDate></item>
<item><title>No date item</title><link>https://example.org/two</link></item>
<item><title>Bad link</title><link>javascript:alert(1)</link><pubDate>Tue, 03 Nov 2026 09:30:00 GMT</pubDate></item>
<item><title>Real item three</title><link>https://example.org/three</link><pubDate>Wed, 04 Nov 2026 10:00:00 +0000</pubDate></item>
</channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom one</title><link href="https://example.org/atom1"/><published>2026-10-01T08:00:00Z</published><summary>S</summary></entry></feed>"""
XXE = b"""<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss><channel><item><title>&x;</title></item></channel></rss>"""


def test_interaction_checker_known_pair(client, student, seeded):
    _, h = student
    r = client.post("/api/interactions/check", headers=h, json={"drugs": ["warfarin", "fluconazole", "paracetamol"]}).json()
    assert len(r["interactions"]) == 1
    i = r["interactions"][0]
    assert {i["drug_a"], i["drug_b"]} == {"Warfarin", "Fluconazole"} and i["severity"] == "major"
    for f in ("mechanism", "consequence", "management", "monitoring"):
        assert i[f]
    assert i["references"] and i["verified"] is False
    assert "Paracetamol + Warfarin" in r["pairs_without_curated_record"] or "Fluconazole + Paracetamol" in r["pairs_without_curated_record"]
    assert "NOT" in r["disclaimer"] or "not mean" in r["disclaimer"].lower()


def test_interaction_order_independent_and_sorted_by_severity(client, student, seeded):
    _, h = student
    a = client.post("/api/interactions/check", headers=h, json={"drugs": ["simvastatin", "clarithromycin", "warfarin", "ibuprofen"]}).json()
    b = client.post("/api/interactions/check", headers=h, json={"drugs": ["ibuprofen", "warfarin", "clarithromycin", "simvastatin"]}).json()
    assert [(x["drug_a"], x["drug_b"]) for x in a["interactions"]] == [(x["drug_a"], x["drug_b"]) for x in b["interactions"]]
    assert a["interactions"][0]["severity"] == "contraindicated"


def test_unknown_drug_and_no_record_are_flagged_not_assumed_safe(client, student, seeded):
    _, h = student
    r = client.post("/api/interactions/check", headers=h, json={"drugs": ["warfarin", "unobtainium"]}).json()
    assert r["unknown_drugs"] == ["unobtainium"] and r["interactions"] == []
    r = client.post("/api/interactions/check", headers=h, json={"drugs": ["amlodipine", "paracetamol"]}).json()
    assert r["interactions"] == [] and r["pairs_without_curated_record"]
    assert client.post("/api/interactions/check", headers=h, json={"drugs": ["warfarin"]}).status_code == 422


def test_all_seeded_interactions_are_referenced_and_unverified(db, seeded):
    rows = db.scalars(select(Interaction)).all()
    assert len(rows) >= 30
    assert all(r.references and r.severity in ("contraindicated", "major", "moderate", "minor") and not r.verified for r in rows)
    assert all(r.drug_a_id < r.drug_b_id for r in rows)  # canonical ordering prevents duplicates


def test_drug_library_search_and_monograph(client, student, seeded):
    _, h = student
    assert [d["generic_name"] for d in client.get("/api/drugs?q=warf", headers=h).json()] == ["Warfarin"]
    assert client.get("/api/drugs?q=Marevan", headers=h).json()[0]["generic_name"] == "Warfarin"  # brand search
    assert client.get("/api/drugs?q=ssri", headers=h).json()
    d = client.get("/api/drugs/warfarin", headers=h).json()
    m = d["monograph"]
    for k in ["mechanism", "indications", "dosage", "administration", "contraindications", "precautions", "adverse_effects", "pregnancy", "breastfeeding",
              "renal_impairment", "hepatic_impairment", "monitoring", "counselling", "references"]:
        assert m[k], k
    assert d["brand_names"] and d["therapeutic_class"] and d["interactions"]
    assert client.get("/api/drugs/zzz", headers=h).status_code == 404


def test_admin_drug_and_interaction_crud(client, admin, student, seeded, db):
    _, ha = admin
    _, hs = student
    r = client.post("/api/admin/drugs", headers=ha, json={"generic_name": "Testdrugine", "therapeutic_class": "Test", "data": {"mechanism": "x"}})
    assert r.status_code == 201
    assert client.post("/api/admin/drugs", headers=ha, json={"generic_name": "Testdrugine"}).status_code == 409
    assert client.get("/api/drugs/testdrugine", headers=hs).status_code == 200
    body = {"drug_a": "testdrugine", "drug_b": "warfarin", "severity": "major", "mechanism": "m", "references": ["Ref A"]}
    assert client.post("/api/admin/interactions", headers=ha, json=body).status_code == 201
    assert client.post("/api/admin/interactions", headers=ha, json={**body, "drug_a": "warfarin", "drug_b": "testdrugine"}).status_code == 409
    assert client.post("/api/admin/interactions", headers=ha, json={**body, "references": []}).status_code == 422  # no unreferenced interactions
    assert client.post("/api/admin/interactions", headers=ha, json={**body, "drug_b": "testdrugine"}).status_code == 422
    assert client.post("/api/admin/interactions", headers=ha, json={**body, "drug_a": "ghost"}).status_code == 422
    r = client.post("/api/interactions/check", headers=hs, json={"drugs": ["testdrugine", "warfarin"]}).json()
    assert len(r["interactions"]) == 1


def test_rss_parsing_skips_undated_and_unsafe_items():
    items = parse_feed(RSS)
    assert len(items) == 4 and items[0]["date"].year == 2026
    assert parse_feed(ATOM)[0]["url"] == "https://example.org/atom1"


def test_xml_entity_attack_rejected():
    import pytest
    from defusedxml.common import DefusedXmlException
    with pytest.raises(DefusedXmlException):
        parse_feed(XXE)


def test_news_fetch_stores_only_valid_dated_items_without_duplicates(db):
    src = NewsSource(name="Test Feed", feed_url="https://feeds.example.org/rss", category="who")
    db.add(src)
    db.commit()
    assert fetch_source(db, src, fetcher=lambda u: RSS) == 2
    assert fetch_source(db, src, fetcher=lambda u: RSS) == 0  # no duplicates on refetch
    items = db.scalars(select(NewsItem).order_by(NewsItem.published_at)).all()
    assert [i.title for i in items] == ["Real item one", "Real item three"]
    assert "<" not in items[0].summary and items[0].source_name == "Test Feed" and items[0].published_at.year == 2026


def test_news_feed_failure_recorded_not_fatal(db):
    src = NewsSource(name="Dead", feed_url="https://dead.example.org/rss")
    db.add(src)
    db.commit()

    def boom(u):
        raise ConnectionError("no route")
    assert fetch_source(db, src, fetcher=boom) == 0
    db.refresh(src)
    assert "ConnectionError" in src.last_error and src.last_fetched_at


def test_admin_news_refresh_and_sources(client, admin, student, seeded, db):
    _, ha = admin
    _, hs = student
    srcs = client.get("/api/admin/news/sources", headers=ha).json()
    assert len(srcs) == 3 and all(s["feed_url"].startswith("https://") for s in srcs)
    assert client.post("/api/admin/news/sources", headers=ha, json={"name": "x", "feed_url": "http://insecure.example/rss"}).status_code == 422
    import app.services.news as N
    out = N.fetch_source
    for s in db.scalars(select(NewsSource)):
        out(db, s, fetcher=lambda u: RSS)
    news = client.get("/api/news", headers=hs).json()
    assert len(news) == 2 and news[0]["published_at"] >= news[1]["published_at"]
    assert client.get("/api/news?q=three", headers=hs).json()[0]["title"] == "Real item three"
    nid = news[0]["id"]
    client.delete(f"/api/admin/news/{nid}", headers=ha)
    assert len(client.get("/api/news", headers=hs).json()) == 1
