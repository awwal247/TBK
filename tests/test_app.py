"""Run with:  pip install pytest  &&  python -m pytest -q   (from the project folder)"""
import json
from datetime import datetime, timedelta
from conftest import register, login
import question_bank as qb


# ---------------------------------------------------------------- question bank
def test_every_grade_and_subject_has_clean_questions():
    for subject in qb.SUBJECTS:
        for g in qb.GRADES:
            qs = qb.get_questions(g, subject)
            assert len(qs) >= 40, (subject, g)
            texts = set()
            for q in qs:
                assert q["grade"] == g and q["subject"] == subject
                assert q["options"][0] == q["answer"]
                assert len(set(q["options"])) == len(q["options"]) >= 3
                assert len(q["text"]) <= 300 and all(len(o) <= 100 for o in q["options"])
                texts.add(q["text"])
            assert len(texts) == len(qs) or subject != "science"   # science questions are all unique


def test_per_grade_functions_exist():
    for g in qb.GRADES:
        for s in qb.SUBJECTS:
            assert callable(getattr(qb, f"get_grade{g}_{s}"))


# ---------------------------------------------------------------- pages and quiz flow
def test_register_and_dashboard_shows_science(client):
    r = register(client, "tester1", 3)
    assert b"Basic Science" in r.data and b"Question of the day" in r.data


def test_questions_are_this_grade_only_and_hide_answers(client, mod):
    register(client, "tester2", 2)
    d = client.get("/api/questions/science").get_json()
    assert d["questions"] and "answer" not in d["questions"][0]
    with mod.app.app_context():
        grades = {mod.db.session.get(mod.Question, q["id"]).grade for q in d["questions"]}
    assert grades == {2}


def test_timed_test_is_saved_and_scored(client, mod):
    register(client, "tester3", 4)
    qs = client.get("/api/questions/math").get_json()["questions"]
    with mod.app.app_context():
        answers = [dict(id=q["id"], choice=mod.db.session.get(mod.Question, q["id"]).answer, ms=900) for q in qs[:5]]
    d = client.post("/api/submit", json=dict(answers=answers)).get_json()
    assert d["score"] == 5 and d["attempted"] == 5
    page = client.get(f"/attempt/{d['attempt_id']}")
    assert page.status_code == 200 and b"Great start" in page.data


def test_hidden_question_is_not_served(client, mod):
    register(client, "tester4", 1)
    with mod.app.app_context():
        q = mod.Question.query.filter_by(subject="science", grade=1).first()
        q.active = False; mod.db.session.commit(); qid = q.id
    ids = [x["id"] for x in client.get("/api/questions/science").get_json()["questions"]]
    assert qid not in ids
    with mod.app.app_context():
        mod.db.session.get(mod.Question, qid).active = True; mod.db.session.commit()


# ---------------------------------------------------------------- practice, qotd, streaks, weak topics
def test_practice_answer_is_checked_and_unranked(client, mod):
    register(client, "tester5", 5)
    q = client.get("/api/questions/english?mode=practice").get_json()["questions"]
    assert len(q) == mod.PRACTICE_ROUND
    with mod.app.app_context():
        right = mod.db.session.get(mod.Question, q[0]["id"]).answer
    assert client.post("/api/practice/check", json=dict(id=q[0]["id"], choice=right)).get_json()["correct"] is True
    assert client.post("/api/practice/check", json=dict(id=q[1]["id"], choice="zzz")).get_json()["correct"] is False
    assert b"No scores yet" in client.get("/leaderboard?subject=english").data   # practice never reaches the board


def test_practice_rejects_other_grade_question(client, mod):
    register(client, "tester6", 1)
    with mod.app.app_context():
        other = mod.Question.query.filter_by(subject="math", grade=5).first().id
    assert client.post("/api/practice/check", json=dict(id=other, choice="1")).status_code == 404


def test_question_of_the_day_once_per_day_and_same_for_grade(client, mod):
    register(client, "tester7", 3)
    q = client.get("/api/qotd").get_json()
    assert not q["done"]
    r = client.post("/api/qotd", json=dict(id=q["id"], choice=q["options"][0])).get_json()
    assert "correct" in r
    again = client.post("/api/qotd", json=dict(id=q["id"], choice=q["options"][1])).get_json()
    assert again.get("already") and client.get("/api/qotd").get_json()["done"]
    with mod.app.app_context():
        u = mod.User.query.filter_by(username="tester7").first()
        assert mod.streak_info(u.id)["current"] == 1


def test_streak_counts_consecutive_days(mod):
    with mod.app.app_context():
        u = mod.User(username="streaky", email="s@x.com", grade=3, is_super=False, password_hash="x")
        mod.db.session.add(u); mod.db.session.commit()
        q = mod.Question.query.first()
        for back in (0, 1, 2, 4):
            mod.db.session.add(mod.PracticeAnswer(user_id=u.id, question_id=q.id, is_correct=True,
                                                  created_at=datetime.utcnow() - timedelta(days=back)))
        mod.db.session.commit()
        s = mod.streak_info(u.id)
        assert s["current"] == 3 and s["best"] == 3


def test_weak_topics_need_enough_low_answers(mod):
    with mod.app.app_context():
        u = mod.User(username="weakling", email="w@x.com", grade=3, is_super=False, password_hash="x")
        mod.db.session.add(u); mod.db.session.commit()
        qs = mod.Question.query.filter_by(subject="science", grade=3, category="matter").all()[:5]
        for i, q in enumerate(qs):
            mod.db.session.add(mod.PracticeAnswer(user_id=u.id, question_id=q.id, is_correct=(i == 0)))
        mod.db.session.commit()
        w = mod.weak_topics(u.id)
        assert w and w[0]["category"] == "matter" and w[0]["acc"] == 20


def test_encouragement_is_always_positive_text():
    from app import encourage
    for acc, n in ((0, 0), (20, 5), (60, 9), (80, 12), (95, 15)):
        assert len(encourage(acc, n)) > 10


# ---------------------------------------------------------------- teachers: classes, question admin, backup
def teacher(client):
    return login(client, "mrs.yusuf.a", "grade3")


def test_pupils_cannot_use_teacher_pages(client):
    register(client, "tester8", 3)
    for url in ("/classes", "/admin/questions", "/admin/backup.json", "/admin/questions/new"):
        assert client.get(url).status_code == 403


def test_class_join_and_class_leaderboard(client, mod):
    teacher(client)
    client.post("/classes", data=dict(name="Gold"))
    with mod.app.app_context():
        code = mod.Classroom.query.filter_by(name="Gold", grade=3).first().code
    client.get("/logout")
    register(client, "classy", 3)
    client.post("/profile/join-class", data=dict(code=code.lower()))
    assert b"Gold" in client.get("/leaderboard?scope=class").data
    client.get("/logout")
    register(client, "wrongg", 4)
    r = client.post("/profile/join-class", data=dict(code=code), follow_redirects=True)
    assert b"wasn" in r.data   # "That class code wasn't found for your grade."


def test_teacher_adds_edits_and_hides_a_question(client, mod):
    teacher(client)
    r = client.post("/admin/questions/new", data=dict(subject="science", category="plants", text="Teacher test question?",
                                                      answer="yes", wrong1="no", wrong2="maybe"), follow_redirects=True)
    assert b"Question added" in r.data
    with mod.app.app_context():
        q = mod.Question.query.filter_by(text="Teacher test question?").one()
        qid = q.id; assert q.grade == 3 and q.active
    client.post(f"/admin/questions/{qid}/edit", data=dict(subject="science", category="plants", text="Teacher test question?",
                                                          answer="indeed", wrong1="no", wrong2="maybe"))
    client.post(f"/admin/questions/{qid}/toggle")
    with mod.app.app_context():
        q = mod.db.session.get(mod.Question, qid)
        assert q.answer == "indeed" and q.active is False
    bad = client.post("/admin/questions/new", data=dict(subject="math", category="x", text="Dup?", answer="1", wrong1="1", wrong2="2"),
                      follow_redirects=True)
    assert b"different" in bad.data


def test_teacher_cannot_edit_other_grade_question(client, mod):
    teacher(client)
    with mod.app.app_context():
        other = mod.Question.query.filter_by(subject="math", grade=5).first().id
    assert client.get(f"/admin/questions/{other}/edit").status_code == 404
    assert client.post(f"/admin/questions/{other}/toggle").status_code == 404


def test_backup_has_no_password_hashes(client):
    teacher(client)
    r = client.get("/admin/backup.json")
    data = json.loads(r.data)
    assert data["grade"] == 3 and data["questions"] and "password" not in r.data.decode().lower()
    assert set(data) >= {"pupils", "attempts", "practice", "classes", "questions"}


def test_leaderboards_are_same_grade_only(client):
    register(client, "g5kid", 5)
    qs = client.get("/api/questions/math").get_json()["questions"]
    client.post("/api/submit", json=dict(answers=[dict(id=qs[0]["id"], choice="x", ms=1)]))
    client.get("/logout")
    register(client, "g2kid", 2)
    assert b"g5kid" not in client.get("/leaderboard?subject=math").data
