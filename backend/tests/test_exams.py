from datetime import timedelta
from sqlalchemy import select
from app.models import ExamAttempt, Question, utcnow


def start(client, h, **kw):
    r = client.post("/api/exams/start", headers=h, json={"exam": "pasco", "count": 10, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def correct_display_answers(db, attempt_id):
    """Independent answer key: map each question's correct ORIGINAL index to the DISPLAYED position."""
    a = db.get(ExamAttempt, attempt_id)
    ans = {}
    for qid in a.question_ids:
        q = db.get(Question, qid)
        if q.qtype != "mcq":
            continue
        order = a.option_orders[qid]
        ans[qid] = [order.index(c) for c in q.correct]
    return ans


def test_question_retrieval_hides_answers(client, student, seeded):
    _, h = student
    qs = client.get("/api/exams/questions?exam=pasco&limit=100", headers=h).json()
    assert len(qs) >= 30
    for q in qs:
        assert "correct" not in q and "explanation" not in q and "model_answer" not in q
    assert client.get("/api/exams/questions?exam=gppqe&category=Pharmacy law", headers=h).json()
    assert client.get("/api/exams/questions?difficulty=hard", headers=h).json()
    assert client.get("/api/exams/questions?qtype=structured", headers=h).json()
    f = client.get("/api/exams/filters?exam=gppqe", headers=h).json()
    assert "Pharmacy law" in f["categories"] and "Pharmaceutical calculations" in f["categories"]


def test_practice_check_reveals_answer(client, student, seeded, db):
    _, h = student
    q = db.scalar(select(Question).where(Question.qtype == "mcq"))
    r = client.post(f"/api/exams/questions/{q.id}/check", headers=h, json={"answer": q.correct}).json()
    assert r["is_correct"] is True and r["explanation"]
    wrong = [i for i in range(len(q.options)) if i not in q.correct][:1]
    assert client.post(f"/api/exams/questions/{q.id}/check", headers=h, json={"answer": wrong}).json()["is_correct"] is False


def test_full_attempt_scoring_perfect_and_zero(client, student, seeded, db):
    _, h = student
    a = start(client, h, qtypes=["mcq"], count=12)
    assert len(a["questions"]) == 12 and all("correct" not in q for q in a["questions"])
    key = correct_display_answers(db, a["id"])
    r = client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h, json={"answers": key}).json()
    assert r["submitted"] and r["score"] == 12 and r["max_score"] == 12
    assert all(q["correct"] for q in r["questions"]) and all(q["explanation"] for q in r["questions"])
    # zero
    b = start(client, h, qtypes=["mcq"], count=8)
    wrong = {}
    for qid, good in correct_display_answers(db, b["id"]).items():
        n = len(db.get(Question, qid).options)
        wrong[qid] = [next(i for i in range(n) if i not in good)]
    r = client.post(f"/api/exams/attempts/{b['id']}/submit", headers=h, json={"answers": wrong}).json()
    assert r["score"] == 0 and r["max_score"] == 8
    # unanswered = zero, no crash
    c = start(client, h, qtypes=["mcq"], count=5)
    assert client.post(f"/api/exams/attempts/{c['id']}/submit", headers=h, json={"answers": {}}).json()["score"] == 0


def test_partial_score_and_breakdown(client, student, seeded, db):
    _, h = student
    a = start(client, h, qtypes=["mcq"], count=10)
    key = correct_display_answers(db, a["id"])
    ids = list(key)
    answers = {i: key[i] for i in ids[:6]}
    r = client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h, json={"answers": answers}).json()
    assert r["score"] == 6 and r["max_score"] == 10
    assert abs(sum(v["score"] for v in r["breakdown"].values()) - 6) < 1e-9
    assert abs(sum(v["max"] for v in r["breakdown"].values()) - 10) < 1e-9


def test_randomisation_of_questions_and_options(client, student, seeded):
    _, h = student
    orders = {tuple(q["id"] for q in start(client, h, qtypes=["mcq"], count=15)["questions"]) for _ in range(5)}
    assert len(orders) > 1
    opts = set()
    for _ in range(8):
        for q in start(client, h, qtypes=["mcq"], count=3, category="Cardiology")["questions"]:
            opts.add((q["id"], tuple(q["options"])))
    per_q = {}
    for qid, o in opts:
        per_q.setdefault(qid, set()).add(o)
    assert any(len(v) > 1 for v in per_q.values())  # options are shuffled between attempts


def test_filters_on_start(client, student, seeded):
    _, h = student
    a = start(client, h, exam="gppqe", category="Pharmacy law", count=50)
    assert all(q["category"] == "Pharmacy law" and q["exam"] == "gppqe" for q in a["questions"])
    assert client.post("/api/exams/start", headers=h, json={"exam": "pasco", "category": "No such"}).status_code == 404
    assert client.post("/api/exams/start", headers=h, json={"exam": "bogus"}).status_code == 422
    a = start(client, h, rotation="mental-health", difficulty="hard", count=5)
    assert all(q["rotation_slug"] == "mental-health" and q["difficulty"] == "hard" for q in a["questions"])


def test_timer_enforced_server_side(client, student, seeded, db):
    _, h = student
    a = start(client, h, qtypes=["mcq"], count=5, time_limit_minutes=10)
    assert a["time_limit_s"] == 600 and 590 < a["seconds_remaining"] <= 600
    att = db.get(ExamAttempt, a["id"])
    key = correct_display_answers(db, a["id"])
    first = next(iter(key))
    # save an answer in time
    assert client.put(f"/api/exams/attempts/{a['id']}/answers", headers=h, json={"answers": {first: key[first]}}).status_code == 200
    # time runs out
    att.started_at = utcnow() - timedelta(minutes=11)
    db.commit()
    r = client.put(f"/api/exams/attempts/{a['id']}/answers", headers=h, json={"answers": {first: [0]}})
    assert r.status_code == 409
    got = client.get(f"/api/exams/attempts/{a['id']}", headers=h).json()
    assert got["submitted"] and got["expired"] and got["score"] == 1  # only the in-time answer counted
    # late submission cannot add answers
    b = start(client, h, qtypes=["mcq"], count=5, time_limit_minutes=5)
    kb = correct_display_answers(db, b["id"])
    db.get(ExamAttempt, b["id"]).started_at = utcnow() - timedelta(minutes=9)
    db.commit()
    r = client.post(f"/api/exams/attempts/{b['id']}/submit", headers=h, json={"answers": kb}).json()
    assert r["expired"] and r["score"] == 0


def test_submit_is_idempotent_and_locked(client, student, seeded, db):
    _, h = student
    a = start(client, h, qtypes=["mcq"], count=4)
    key = correct_display_answers(db, a["id"])
    s1 = client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h, json={"answers": key}).json()
    s2 = client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h, json={"answers": {}}).json()
    assert s1["score"] == s2["score"] == 4
    assert client.put(f"/api/exams/attempts/{a['id']}/answers", headers=h, json={"answers": {}}).status_code == 409


def test_cannot_see_answers_before_submit_or_others_attempts(client, student, seeded, db):
    from conftest import make_user, login
    u, h = student
    a = start(client, h, qtypes=["mcq"], count=3)
    got = client.get(f"/api/exams/attempts/{a['id']}", headers=h).json()
    assert all("correct" not in q and "explanation" not in q for q in got["questions"])
    make_user(db, "o@example.com")
    h2 = login(client, "o@example.com")
    assert client.get(f"/api/exams/attempts/{a['id']}", headers=h2).status_code == 404
    assert client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h2, json={"answers": {}}).status_code == 404


def test_structured_self_marked_scoring(client, student, seeded, db):
    _, h = student
    a = start(client, h, qtypes=["structured"], count=1)
    q = a["questions"][0]
    mp = len(db.get(Question, q["id"]).marking_points)
    r = client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h, json={"answers": {q["id"]: 99}}).json()
    assert r["max_score"] == mp and r["score"] == mp  # self-score capped at maximum
    assert r["questions"][0]["model_answer"]


def test_results_and_performance_analytics(client, student, seeded, db):
    _, h = student
    assert client.get("/api/exams/analytics", headers=h).json()["attempts"] == 0
    a = start(client, h, qtypes=["mcq"], count=10)
    key = correct_display_answers(db, a["id"])
    client.post(f"/api/exams/attempts/{a['id']}/submit", headers=h, json={"answers": key})
    b = start(client, h, qtypes=["mcq"], count=10)
    client.post(f"/api/exams/attempts/{b['id']}/submit", headers=h, json={"answers": {}})
    an = client.get("/api/exams/analytics", headers=h).json()
    assert an["attempts"] == 2 and an["average_percent"] == 50.0 and an["best_percent"] == 100.0
    assert len(an["trend"]) == 2 and an["by_category"] and an["weakest"][0]["percent"] <= an["by_category"][-1]["percent"]
    hist = client.get("/api/exams/attempts", headers=h).json()
    assert len(hist) == 2 and all(x["submitted_at"] for x in hist)
    assert client.get("/api/dashboard", headers=h).json()["stats"]["average_score"] == 50.0


def test_bookmarked_questions(client, student, seeded, db):
    _, h = student
    qs = client.get("/api/exams/questions?exam=pasco&limit=3", headers=h).json()
    for q in qs[:2]:
        client.put("/api/bookmarks", headers=h, json={"kind": "question", "ref_id": q["id"]})
    only = client.get("/api/exams/questions?bookmarked=true", headers=h).json()
    assert {q["id"] for q in only} == {q["id"] for q in qs[:2]}
    a = start(client, h, bookmarked_only=True)
    assert len(a["questions"]) == 2


def test_admin_question_management_and_import(client, admin, student, seeded, db):
    _, ha = admin
    _, hs = student
    q = {"exam": "pasco", "qtype": "mcq", "stem": "Which is a loop diuretic?", "options": ["Furosemide", "Spironolactone", "Amiloride"], "correct": [0],
         "explanation": "Furosemide acts on the loop of Henle.", "category": "Cardiology", "difficulty": "easy", "year": 2022, "source": "PASCO 2022 (supplied by admin)", "is_original": False}
    r = client.post("/api/admin/questions", headers=ha, json=q)
    assert r.status_code == 201
    qid = r.json()["id"]
    assert db.get(Question, qid).year == 2022 and not db.get(Question, qid).is_original
    # year filtering
    got = client.get("/api/exams/questions?year=2022", headers=hs).json()
    assert [x["id"] for x in got] == [qid]
    # validation
    assert client.post("/api/admin/questions", headers=ha, json={**q, "correct": [7]}).status_code == 422
    assert client.post("/api/admin/questions", headers=ha, json={**q, "explanation": ""}).status_code == 422
    assert client.post("/api/admin/questions", headers=ha, json={**q, "year": None}).status_code == 422  # past paper needs a year
    assert client.post("/api/admin/questions", headers=ha, json={**q, "qtype": "structured", "marking_points": []}).status_code == 422
    # edit answer
    assert client.put(f"/api/admin/questions/{qid}", headers=ha, json={**q, "correct": [1], "explanation": "Changed"}).status_code == 200
    assert db.get(Question, qid).correct == [1]
    # bulk import is all-or-nothing
    bad = {"questions": [q, {**q, "correct": [9]}]}
    n0 = len(db.scalars(select(Question)).all())
    assert client.post("/api/admin/questions/import", headers=ha, json=bad).status_code == 422
    assert len(db.scalars(select(Question)).all()) == n0
    assert client.post("/api/admin/questions/import", headers=ha, json={"questions": [q, q]}).json()["imported"] == 2
    # unpublish hides from students
    client.delete(f"/api/admin/questions/{qid}", headers=ha)
    assert qid not in [x["id"] for x in client.get("/api/exams/questions?year=2022", headers=hs).json()]
    assert client.post("/api/admin/questions", headers=hs, json=q).status_code == 403


def test_generated_calculation_questions_are_correct(seeded, db):
    """GPPQE calculation questions were generated by the calculators: verify with independent arithmetic."""
    qs = {q.stem: q for q in db.scalars(select(Question).where(Question.category == "Pharmaceutical calculations"))}
    def ans(stem_start):
        q = next(v for k, v in qs.items() if k.startswith(stem_start))
        return q.options[q.correct[0]]
    assert ans("Infuse 1000 mL over 8 hours") == "125 mL/h"
    assert ans("500 mL over 4 hours with a 20") == "41.7 drops/min"
    assert ans("Paracetamol 15 mg/kg/dose for a 14-kg") == "210 mg"
    assert ans("How many mL of a 10% stock") == "20 mL"
    assert ans("How many grams of sodium chloride") == "4.5 g"
    assert ans("BMI of an adult weighing 80 kg") == "26.1 kg/m²"
    assert ans("CKD-EPI 2021 eGFR") == "68.6"
