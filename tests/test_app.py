"""Run with:  pip install pytest  &&  python -m pytest -q   (from the project folder)"""
import json
import os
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


# ---------------------------------------------------------------- phase 3
def test_reading_questions_exist_for_grades_3_to_5():
    for g in (3, 4, 5):
        assert [q for q in qb.get_questions(g, "english") if q["category"] == "reading"]
    assert not [q for q in qb.get_questions(2, "english") if q["category"] == "reading"]


def test_seed_tops_up_missing_topics_without_duplicating(mod):
    with mod.app.app_context():
        n = mod.Question.query.filter_by(subject="english", grade=4).count()
        mod.Question.query.filter_by(subject="english", grade=4, category="reading").delete()
        mod.db.session.commit()
        mod.seed(); mod.seed()
        assert mod.Question.query.filter_by(subject="english", grade=4).count() == n


def test_temporary_password_forces_a_change(client, mod):
    register(client, "forgetful", 3)
    client.get("/logout")
    teacher(client)
    with mod.app.app_context():
        uid = mod.User.query.filter_by(username="forgetful").first().id
    r = client.post(f"/report/student/{uid}/reset-password", data=dict(password="temp1234"), follow_redirects=True)
    assert b"temp1234" in r.data
    client.get("/logout")
    login(client, "forgetful", "temp1234")
    r = client.get("/dashboard")
    assert r.status_code == 302 and "/profile" in r.headers["Location"]
    assert client.get("/api/questions/math").status_code == 403
    same = client.post("/profile", data=dict(current_password="temp1234", new_password="temp1234", confirm_password="temp1234"), follow_redirects=True)
    assert b"different" in same.data
    client.post("/profile", data=dict(current_password="temp1234", new_password="brandnew1", confirm_password="brandnew1"))
    assert client.get("/dashboard").status_code == 200
    client.get("/logout")
    assert b"Invalid" in login(client, "forgetful", "temp1234").data


def test_homework_completes_only_with_a_new_qualifying_test(client, mod):
    register(client, "worker", 5)
    qs = client.get("/api/questions/science").get_json()["questions"]
    def right(q):
        with mod.app.app_context():
            return mod.db.session.get(mod.Question, q["id"]).answer
    old = [dict(id=q["id"], choice=right(q), ms=1) for q in qs[:6]]
    client.post("/api/submit", json=dict(answers=old))   # before the homework exists: must not count
    client.get("/logout")
    login(client, "master.nuraen", "grade5")
    due = (datetime.utcnow() + timedelta(days=3)).strftime("%Y-%m-%d")
    import time; time.sleep(1.1)
    client.post("/homework", data=dict(title="Science drill", subject="science", min_score="3", due=due))
    with mod.app.app_context():
        a = mod.Assignment.query.filter_by(title="Science drill").one(); aid = a.id
    assert b"0 of" in client.get("/homework").data or b"Science drill" in client.get("/homework").data
    client.get("/logout")
    login(client, "worker")
    dash = client.get("/dashboard").data
    assert b"Science drill" in dash and b'class="ok-pill">Done' not in dash
    qs = client.get("/api/questions/science").get_json()["questions"]
    new = [dict(id=q["id"], choice=right(q), ms=1) for q in qs[:4]]
    client.post("/api/submit", json=dict(answers=new))
    with mod.app.app_context():
        u = mod.User.query.filter_by(username="worker").one()
        assert u.id in mod.done_users(mod.db.session.get(mod.Assignment, aid), [u.id])
    client.get("/logout")
    login(client, "master.nuraen", "grade5")
    assert b"worker" in client.get(f"/homework/{aid}").data


def test_announcement_and_weekly_goal(client, mod):
    login(client, "miss.mercy", "grade4")
    client.post("/announcements", data=dict(kind="message", text="Test on Friday"))
    client.post("/announcements", data=dict(kind="goal", target="50"))
    client.get("/logout")
    register(client, "reader4", 4)
    html = client.get("/dashboard").data
    assert b"Test on Friday" in html and b"Class goal" in html
    with mod.app.app_context():
        g = mod.goal_progress(4)
        assert g["target"] == 50 and g["done"] >= 0


def test_xp_levels_follow_correct_answers(mod):
    with mod.app.app_context():
        u = mod.User(username="xpkid", email="xp@x.com", grade=3, is_super=False, password_hash="x")
        mod.db.session.add(u); mod.db.session.commit()
        assert mod.xp_info(u.id)["name"] == "Rookie"
        mod.db.session.add(mod.Attempt(user_id=u.id, subject="math", score=12, attempted=14)); mod.db.session.commit()
        x = mod.xp_info(u.id)   # 12 correct x 10 + 5 for finishing the test = 125 XP
        assert x["xp"] == 125 and x["level"] == 2 and x["name"] == "Explorer" and x["to_next"] == 125
        mod.db.session.add(mod.PracticeAnswer(user_id=u.id, question_id=1, kind="qotd", is_correct=True)); mod.db.session.commit()
        assert mod.xp_info(u.id)["xp"] == 135            # a correct question of the day adds 10 on top


def test_report_card_pdf(client, mod):
    register(client, "carded", 3)
    client.get("/logout")
    teacher(client)
    with mod.app.app_context():
        uid = mod.User.query.filter_by(username="carded").first().id
    r = client.get(f"/report/student/{uid}/card.pdf?days=30&comment=Well+done+<b>x</b>")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"


def test_year_end_moves_pupils_up_and_archives_leavers(client, mod):
    register(client, "mover", 1)
    qs = client.get("/api/questions/math").get_json()["questions"]
    client.post("/api/submit", json=dict(answers=[dict(id=qs[0]["id"], choice="x", ms=1)]))
    client.get("/logout")
    login(client, "miss.islamiyyah", "grade1")
    client.post("/admin/year-end", data=dict(confirm="yes", fresh="1"))
    with mod.app.app_context():
        u = mod.User.query.filter_by(username="mover").one()
        assert u.grade == 2 and mod.Attempt.query.filter_by(user_id=u.id).count() == 0
    client.get("/logout")
    register(client, "leaver", 5)
    client.get("/logout")
    login(client, "master.nuraen", "grade5")
    client.post("/admin/year-end", data=dict(confirm="yes"))
    client.get("/logout")
    # leavers can still sign in and see their own data, but cannot play
    assert b"Archived account" in login(client, "leaver").data
    assert client.get("/results").status_code == 200 and client.get("/profile").status_code == 200
    assert client.get("/quiz/math").status_code == 302 and client.get("/practice/math").status_code == 302
    assert client.get("/api/questions/math").status_code == 403
    assert client.post("/api/submit", json=dict(answers=[])).status_code == 403
    assert client.get("/api/qotd").status_code == 403
    assert client.post("/api/practice/check", json=dict(id=1, choice="x")).status_code == 403
    client.get("/logout")
    login(client, "master.nuraen", "grade5")
    assert b"leaver" not in client.get("/report").data


def test_installable_app_files(client):
    m = client.get("/manifest.webmanifest").get_json()
    assert m["display"] == "standalone" and len(m["icons"]) == 3
    for i in m["icons"]: assert client.get(i["src"]).status_code == 200
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["Service-Worker-Allowed"] == "/"
    assert client.get("/offline").status_code == 200


def test_teacher_tools_hub_is_teacher_only(client):
    register(client, "nosy", 3)
    assert client.get("/tools").status_code == 403 and client.get("/homework").status_code == 403
    client.get("/logout")
    teacher(client)
    assert client.get("/tools").status_code == 200


# ---------------------------------------------------------------- security: lockout, CSRF, secret key
def test_three_failed_signins_lock_that_ip_and_username(client, mod):
    register(client, "lockme", 3)
    client.get("/logout")
    for i in range(2):
        r = login(client, "lockme", "wrong")
        assert b"Invalid" in r.data
    r = client.post("/login", data=dict(username="lockme", password="wrong"))
    assert r.status_code == 429 and b"Too many failed" in r.data
    r = client.post("/login", data=dict(username="lockme", password="BlueMango47x"))   # right password, still locked
    assert r.status_code == 429
    r = client.post("/login", data=dict(username="lockme", password="BlueMango47x"), headers={"X-Forwarded-For": "9.9.9.9"})
    assert r.status_code == 302   # another address is not locked by the pair rule
    with mod.app.app_context():
        mod.LoginFailure.query.filter_by(username="lockme").delete(); mod.db.session.commit()


def test_success_clears_earlier_failures(client, mod):
    register(client, "forgiving", 3)
    client.get("/logout")
    login(client, "forgiving", "bad"); login(client, "forgiving", "bad")
    assert login(client, "forgiving").status_code == 200
    client.get("/logout")
    for _ in range(2): login(client, "forgiving", "bad")
    assert client.post("/login", data=dict(username="forgiving", password="BlueMango47x")).status_code == 302   # counter restarted


def test_lockout_expires_after_fifteen_minutes(client, mod):
    for _ in range(3): login(client, "ghost.user", "x")
    assert client.post("/login", data=dict(username="ghost.user", password="x")).status_code == 429
    with mod.app.app_context():
        for r in mod.LoginFailure.query.filter_by(username="ghost.user"): r.created_at = datetime.utcnow() - timedelta(minutes=16)
        mod.db.session.commit()
    assert client.post("/login", data=dict(username="ghost.user", password="x")).status_code == 200


def test_ten_failures_from_many_addresses_lock_the_username(client, mod):
    for i in range(10):
        client.post("/login", data=dict(username="spread.attack", password="x"), headers={"X-Forwarded-For": f"1.1.1.{i}"})
    r = client.post("/login", data=dict(username="spread.attack", password="x"), headers={"X-Forwarded-For": "1.1.1.200"})
    assert r.status_code == 429


def test_csrf_blocks_posts_without_a_token(client, mod):
    mod.app.config["CSRF_ENABLED"] = True
    try:
        assert client.post("/register", data=dict(username="csrfkid", email="c@x.com", password="BlueMango47x", grade="3")).status_code == 400
        page = client.get("/register").data.decode()
        token = page.split('name="csrf_token" value="')[1].split('"')[0]
        r = client.post("/register", data=dict(username="csrfkid", email="c@x.com", password="BlueMango47x", grade="3", csrf_token=token))
        assert r.status_code == 302
        assert client.post("/api/submit", json=dict(answers=[])).status_code == 400   # API needs the header
        meta = client.get("/dashboard").data.decode().split('name="csrf-token" content="')[1].split('"')[0]
        r = client.post("/api/submit", json=dict(answers=[]), headers={"X-CSRF-Token": meta})
        assert r.status_code == 400 and b"No active quiz" in r.data   # got past CSRF, failed for the normal reason
        assert client.post("/profile/leave-class", data=dict(csrf_token="wrong")).status_code == 400
    finally:
        mod.app.config["CSRF_ENABLED"] = False


def test_every_post_form_has_a_token():
    import glob, re
    for f in glob.glob(os.path.join(os.path.dirname(__file__), "..", "templates", "*.html")):
        for tag in re.findall(r'<form[^>]*method="post"[^>]*>[^\n]{0,80}', open(f).read()):
            assert "csrf_token" in tag, (f, tag)


def test_refuses_to_start_on_vercel_without_a_strong_secret():
    import subprocess, sys, tempfile
    root = os.path.join(os.path.dirname(__file__), "..")
    env = dict(os.environ, VERCEL="1", DATABASE_URL="sqlite:///" + os.path.join(tempfile.mkdtemp(), "x.db"))
    env.pop("SECRET_KEY", None); env.pop("ENABLE_RLS", None); env.pop("ADMIN_DATABASE_URL", None)
    r = subprocess.run([sys.executable, "-c", "import app"], cwd=root, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "SECRET_KEY" in r.stderr
    env["SECRET_KEY"] = "x" * 40
    ok = subprocess.run([sys.executable, "-c", "import app"], cwd=root, env=env, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stderr[-400:]


def test_forms_built_by_javascript_carry_the_csrf_token():
    js = open(os.path.join(os.path.dirname(__file__), "..", "static", "report.js")).read()
    assert js.count("<form") == 1 and "csrf_token" in js   # the side-panel "Remove account" form is created in JS


# ---------------------------------------------------------------- phase 4: speed and security hardening
def test_security_headers_and_csp_nonce(client):
    r = client.get("/login")
    csp = r.headers["Content-Security-Policy"]
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in csp and "script-src 'self' 'nonce-" in csp and "'unsafe-inline'" not in csp.split("style-src")[0]
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert f'nonce="{nonce}"' in r.get_data(as_text=True)          # the page's own inline script carries this request's nonce
    assert client.get("/login").headers["Content-Security-Policy"] != csp   # fresh nonce on every request


def test_every_inline_script_has_a_nonce():
    import glob, re
    for f in glob.glob(os.path.join(os.path.dirname(__file__), "..", "templates", "*.html")):
        for tag in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", open(f).read()):
            assert "nonce=" in tag, (f, tag)
        assert not re.search(r"\son(click|load|submit|change|error)=", open(f).read()), f   # inline handlers would be blocked by the CSP


def test_common_and_username_passwords_are_rejected(client):
    for bad in ("password1", "123456", "Qwerty123", "iloveyou", "grade3"):
        r = client.post("/register", data=dict(username="weakpw", email="w@x.com", password=bad, confirm_password=bad, grade="3"))
        assert r.status_code == 200 and b"easy to guess" in r.data, bad
    r = client.post("/register", data=dict(username="sadiq2015", email="s@x.com", password="sadiq2015", grade="3"))
    assert b"can&#39;t be your username" in r.data or b"can't be your username" in r.data
    ok = client.post("/register", data=dict(username="goodpw", email="g@x.com", password="BlueMango47x", grade="3"))
    assert ok.status_code == 302


def test_leaked_password_is_rejected_and_service_outage_never_blocks(client, monkeypatch, mod):
    monkeypatch.setattr(mod, "_pwned_count", lambda pw: 120)
    r = client.post("/register", data=dict(username="leaky", email="l@x.com", password="Sunflower2019!", grade="3"))
    assert b"data leaks" in r.data
    monkeypatch.undo()
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    assert mod.__dict__["_pwned_count"].__name__ == "_pwned_count"
    from app import _pwned_count
    assert _pwned_count("whatever-123") == 0     # unreachable service: fail open


def test_pwned_range_answer_is_parsed(monkeypatch, mod):
    import hashlib, io, urllib.request
    monkeypatch.undo()   # use the real _pwned_count (the autouse fixture stubs it), with a fake network
    sha = hashlib.sha1(b"Sunflower2019!").hexdigest().upper()
    body = f"0000000000000000000000000000000000A:0\n{sha[5:]}:77\n".encode()
    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass
    seen = {}
    def fake(req, timeout=0): seen["url"] = req.full_url; return R(body)
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    from app import _pwned_count
    assert _pwned_count("Sunflower2019!") == 77
    assert seen["url"].endswith(sha[:5]) and sha[5:] not in seen["url"]   # only the 5-character prefix is sent


def test_teacher_on_default_password_must_choose_a_new_one(client, mod):
    mod.app.config["FORCE_TEACHER_PASSWORD_CHANGE"] = True
    login(client, "miss.islamiyyah", "grade1")
    r = client.get("/tools")
    assert r.status_code == 302 and "/profile" in r.headers["Location"]
    weak = client.post("/profile", data=dict(current_password="grade1", new_password="password123", confirm_password="password123"), follow_redirects=True)
    assert b"easy to guess" in weak.data
    client.post("/profile", data=dict(current_password="grade1", new_password="Orange-Kite-Seven", confirm_password="Orange-Kite-Seven"))
    assert client.get("/tools").status_code == 200
    client.get("/logout")
    assert client.post("/login", data=dict(username="miss.islamiyyah", password="Orange-Kite-Seven")).status_code == 302
    assert client.get("/tools").status_code == 200       # no longer on the default, so no forced change
    with mod.app.app_context():   # put the default back so other tests can keep using it
        from werkzeug.security import generate_password_hash
        u = mod.User.query.filter_by(username="miss.islamiyyah").one(); u.password_hash = generate_password_hash("grade1"); mod.db.session.commit()


def _count_queries(mod, fn):
    from sqlalchemy import event
    n = []
    def hook(*a): n.append(1)
    event.listen(mod.db.engine, "before_cursor_execute", hook)
    try: fn()
    finally: event.remove(mod.db.engine, "before_cursor_execute", hook)
    return len(n)


def test_teacher_report_uses_a_fixed_number_of_queries(mod):
    from werkzeug.security import generate_password_hash
    with mod.app.app_context():
        def mk(count):
            for i in range(count):
                u = mod.User(username=f"bulk{count}_{i}", email=f"b{count}_{i}@x.com", grade=2, password_hash=generate_password_hash("x"))
                mod.db.session.add(u); mod.db.session.flush()
                q = mod.Question.query.filter_by(subject="mult").first()
                at = mod.Attempt(user_id=u.id, subject="mult", score=1, attempted=2, duration_s=30)
                mod.db.session.add(at); mod.db.session.flush()
                mod.db.session.add(mod.AttemptAnswer(attempt_id=at.id, question_id=q.id, chosen="1", is_correct=True, time_ms=800))
                mod.db.session.add(mod.PracticeAnswer(user_id=u.id, question_id=q.id, is_correct=False))
            mod.db.session.commit()
        mk(3); few = [u for u in mod.User.query.filter(mod.User.username.like("bulk3_%"))]
        mk(30); many = [u for u in mod.User.query.filter(mod.User.username.like("bulk%"))]
        n_few = _count_queries(mod, lambda: mod.student_stats_many(few))
        n_many = _count_queries(mod, lambda: mod.student_stats_many(many))
        assert n_few == n_many <= 6, (n_few, n_many)


def test_cold_start_skips_setup_when_nothing_changed(mod):
    with mod.app.app_context():
        mod.init_database()                                   # make sure the signature is stored
        assert _count_queries(mod, mod.init_database) <= 2    # one lookup instead of dozens of table checks and seeding
        mod.db.session.get(mod.AppMeta, "init_signature").value = "stale"; mod.db.session.commit()
        mod.init_database()                                   # a changed bank or schema runs the full set-up again
        assert mod.db.session.get(mod.AppMeta, "init_signature").value == mod._init_signature()


def test_loading_feedback_is_wired_in():
    root = os.path.join(os.path.dirname(__file__), "..")
    js = open(os.path.join(root, "static", "app.js")).read(); css = open(os.path.join(root, "static", "style.css")).read()
    assert "nprog" in js and "__startBusy" in js and "pageshow" in js and "#nprog" in css and ".spinner" in css
    assert 'data-busy="Signing in' in open(os.path.join(root, "templates", "login.html")).read()


def test_teacher_passwords_are_restored_once_and_then_left_alone(client, mod):
    from werkzeug.security import generate_password_hash
    with mod.app.app_context():   # simulate teachers locked out by the earlier version
        for u in mod.User.query.filter_by(is_super=True).all(): u.password_hash = generate_password_hash("random-unknown-x")
        mod.db.session.delete(mod.db.session.get(mod.AppMeta, "teacher_pw_restore")) if mod.db.session.get(mod.AppMeta, "teacher_pw_restore") else None
        mod.db.session.commit()
        mod.restore_default_teacher_passwords()
    assert client.post("/login", data=dict(username="master.nuraen", password="grade5")).status_code == 302
    client.get("/logout")
    with mod.app.app_context():   # a teacher's own new password is never overwritten after that
        u = mod.User.query.filter_by(username="master.nuraen").one(); u.password_hash = generate_password_hash("Own-New-Pass-88"); mod.db.session.commit()
        mod.restore_default_teacher_passwords()
    assert client.post("/login", data=dict(username="master.nuraen", password="Own-New-Pass-88")).status_code == 302
    with mod.app.app_context():   # put the default back so other tests can keep using it
        u = mod.User.query.filter_by(username="master.nuraen").one(); u.password_hash = generate_password_hash("grade5"); mod.db.session.commit()


def test_oversized_request_is_refused(client):
    r = client.post("/login", data=dict(username="x", password="y" * (2 * 1024 * 1024)))
    assert r.status_code == 413


def test_audit_log_records_teacher_actions_for_own_grade_only(client, mod):
    register(client, "audited", 1); client.get("/logout")
    login(client, "miss.islamiyyah", "grade1")
    with mod.app.app_context():
        uid = mod.User.query.filter_by(username="audited").one().id
        qq = mod.Question.query.filter_by(grade=1).first(); qq.active = True; mod.db.session.commit(); qid = qq.id   # start visible, so the toggle hides it
    client.post(f"/report/student/{uid}/reset-password", data=dict(password="Tmp-pass-77"))
    client.post(f"/admin/questions/{qid}/toggle")
    client.post(f"/report/student/{uid}/delete", data=dict(confirm="yes"))
    client.get("/tools")   # shows (and so clears) the one-time flash messages, which do contain the temporary password
    page = client.get("/admin/audit").get_data(as_text=True)
    assert "Password reset" in page and "Question hidden" in page and "Pupil removed" in page and "Tmp-pass-77" not in page
    client.get("/logout")
    login(client, "mrs.yusuf.so", "grade2")                 # a Grade 2 teacher sees none of it
    assert "audited" not in client.get("/admin/audit").get_data(as_text=True)
    client.get("/logout")
    register(client, "pupil_peek", 1)
    assert client.get("/admin/audit").status_code in (302, 403)          # pupils cannot open it
    with mod.app.app_context():
        mod.Question.query.get(qid).active = True; mod.db.session.commit()


def test_setup_link_is_hidden_without_the_right_token(client, monkeypatch):
    assert client.get("/setup/rls?token=whatever").status_code == 404           # no SETUP_TOKEN configured at all
    monkeypatch.setenv("SETUP_TOKEN", "t" * 30)
    assert client.get("/setup/rls").status_code == 404
    assert client.get("/setup/rls?token=" + "x" * 30).status_code == 404
    monkeypatch.setenv("SETUP_TOKEN", "short")
    assert client.get("/setup/rls?token=short").status_code == 404              # a short token never works
    monkeypatch.setenv("SETUP_TOKEN", "t" * 30)
    if str(client.application.config["SQLALCHEMY_DATABASE_URI"]).startswith("sqlite"):   # right token, but SQLite cannot do row-level security
        r = client.get("/setup/rls?token=" + "t" * 30)
        assert r.status_code == 400 and b"Postgres" in r.data


def test_avatar_can_be_chosen_and_shows_on_dashboard_and_leaderboard(client, mod):
    register(client, "avakid", 3)
    assert "\U0001F98A" not in client.get("/dashboard").get_data(as_text=True)
    client.post("/profile/avatar", data=dict(avatar="fox"))
    assert "\U0001F98A" in client.get("/dashboard").get_data(as_text=True)
    r = client.post("/profile/avatar", data=dict(avatar="not-an-avatar"), follow_redirects=True)
    assert b"choose one of the avatars" in r.data
    with mod.app.app_context():
        assert mod.User.query.filter_by(username="avakid").one().avatar == "fox"


def test_quiz_countdown_begin_restarts_the_server_clock(client):
    register(client, "countkid", 2)
    client.get("/api/questions/math")
    assert client.post("/api/quiz/begin").status_code == 200


def test_countdown_begin_needs_the_csrf_token_too(client, mod):
    register(client, "countkid2", 2)
    client.get("/api/questions/math")
    mod.app.config["CSRF_ENABLED"] = True
    try: assert client.post("/api/quiz/begin").status_code == 400
    finally: mod.app.config["CSRF_ENABLED"] = False


def test_inactive_pupils_are_flagged_for_the_teacher(client, mod):
    register(client, "sleepykid", 5); client.get("/logout")
    with mod.app.app_context():
        u = mod.User.query.filter_by(username="sleepykid").one(); u.created_at = datetime.utcnow() - timedelta(days=30); mod.db.session.commit()
    login(client, "master.nuraen", "grade5")
    page = client.get("/report?inactive=1").get_data(as_text=True)
    assert "sleepykid" in page
    with mod.app.app_context():
        st = mod.student_stats_many([mod.User.query.filter_by(username="sleepykid").one()])[0]
        assert st["inactive"] and st["never"] and st["idle_days"] >= 29


def test_healthz_reports_status_without_secrets(client):
    r = client.get("/healthz")
    assert r.status_code == 200 and r.get_json()["database_ready"] is True
    assert "postgresql" not in r.get_data(as_text=True) and "SECRET" not in r.get_data(as_text=True).replace("has_SECRET_KEY", "")


def test_result_page_still_renders_after_a_test(client):
    register(client, "resultkid", 3)
    qs = client.get("/api/questions/math").get_json()["questions"]
    d = client.post("/api/submit", json=dict(answers=[dict(id=q["id"], choice="x", ms=500) for q in qs[:3]])).get_json()
    assert client.get(f"/attempt/{d['attempt_id']}").status_code == 200


def test_database_failure_during_a_request_shows_a_friendly_page_not_a_crash(client, mod, monkeypatch):
    register(client, "dbdown", 3)
    mod.app.config["PROPAGATE_EXCEPTIONS"] = False
    mod.app.testing = False
    def boom(*a, **k): raise RuntimeError("connection lost")
    monkeypatch.setattr(mod.db.session, "get", boom)
    monkeypatch.setattr(mod, "init_db", lambda: False)      # and it cannot reconnect either
    try:
        r = client.get("/dashboard")
        assert r.status_code in (500, 503) and b"<html" in r.data     # a normal error page, not an unhandled crash
    finally:
        mod.app.testing = True; mod.DB_STATE["ready"] = True


def test_xp_ranking_class_grade_school_and_classes(client, mod):
    with mod.app.app_context():
        cl = mod.Classroom(name="Gold", code="GOLD1234", grade=3); mod.db.session.add(cl); mod.db.session.commit(); cid = cl.id
        mk = lambda n, g, c: mod.User(username=n, email=n + "@x.com", grade=g, is_super=False, password_hash="x", class_id=c)
        a, b, c5 = mk("xpa", 3, cid), mk("xpb", 3, cid), mk("xpc", 5, None)
        mod.db.session.add_all([a, b, c5]); mod.db.session.commit()
        mod.db.session.add_all([mod.Attempt(user_id=a.id, subject="math", score=10, attempted=10),
                                mod.Attempt(user_id=b.id, subject="math", score=2, attempted=4),
                                mod.Attempt(user_id=c5.id, subject="math", score=20, attempted=20)])
        mod.db.session.commit()
        rows = mod.xp_board()
        by = {r["name"]: r for r in rows}
        assert by["xpc"]["xp"] == 205 and by["xpc"]["rank"] < by["xpa"]["rank"] < by["xpb"]["rank"] and by["xpa"]["xp"] == 105
    register(client, "xpme", 3)
    assert b"xpc" in client.get("/ranking?scope=school").data       # whole school shows other grades
    g3 = client.get("/ranking?scope=grade").data
    assert b"xpa" in g3 and b"xpc" not in g3                         # grade view stays in the grade
    assert b"Gold" in client.get("/ranking?scope=classes").data
    assert client.get("/ranking").status_code == 200
    client.get("/logout"); teacher(client)
    assert client.get("/ranking?scope=school").status_code == 200 and b"Gold" in client.get("/ranking?scope=classes").data
    assert b"xpa" in client.get("/ranking?scope=class&class_id=" + str(cid)).data
