import os, json, random, csv, io, time
from datetime import datetime, timedelta
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for, session,
                   jsonify, flash, Response, abort)
from flask_sqlalchemy import SQLAlchemy
from collections import defaultdict
from sqlalchemy import func, inspect, text
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))


def _db_uri():
    """DATABASE_URL (Neon/Postgres) when set, otherwise the local SQLite file."""
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        if os.environ.get("VERCEL"):   # the project folder is read-only on Vercel; /tmp works but is wiped, so data won't persist
            print("WARNING: DATABASE_URL is not set on Vercel. Using a temporary SQLite file. Add DATABASE_URL in Project Settings > Environment Variables.", flush=True)
            return "sqlite:////tmp/sixty.db"
        return "sqlite:///" + os.path.join(BASE, "sixty.db")
    if url.startswith("postgres://"): url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"): url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DB_URI = _db_uri()
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-me-in-production"),
    SQLALCHEMY_DATABASE_URI=DB_URI,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),   # used when "Remember me" is ticked
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),   # Vercel is always HTTPS
)
if DB_URI.startswith("postgresql"):   # serverless + Neon pooler: reconnect cleanly, no server-side prepared statements
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 300,
                                               "connect_args": {"prepare_threshold": None}}
db = SQLAlchemy(app)
SUBJECTS = {"english": "English", "math": "Math", "mult": "Multiplication"}
LABELS = {"english": "English", "math": "Mathematics", "mult": "Multiplication"}   # UI labels (SUBJECTS stays as-is for exports)
ICONS = {"english": "book", "math": "calc", "mult": "times"}                       # names in the SVG icon sprite
# Achievement thresholds (all achievements are computed from saved attempts, nothing is stored separately)
STAR_TARGET = {"math": 15, "english": 12, "mult": 15}   # best score needed for each subject badge
SPEED_TARGET = 20                                        # answers in a single 60-second test
PERFECT_MIN = 10                                         # a "perfect score" needs at least this many answers
DAILY_GOAL = 2                                           # tests per (UTC) day for the daily goal
INACTIVE_DAYS = 7                                        # teacher report: flag students with no test for this many days
XP_PER_CORRECT, XP_PER_TEST = 10, 5                      # XP = 10 per correct answer + 5 per completed test
LEVELS = [(0, "Rookie"), (100, "Explorer"), (250, "Quick Thinker"), (450, "Sharp Mind"), (700, "Brain Spark"),
          (1000, "Number Ninja"), (1400, "Word Wizard"), (1900, "Champion"), (2500, "Legend")]   # (XP needed, name)
AVATARS = {"fox": "🦊", "owl": "🦉", "lion": "🦁", "panda": "🐼", "cat": "🐱", "dog": "🐶", "rabbit": "🐰",
           "unicorn": "🦄", "dino": "🦖", "octopus": "🐙", "robot": "🤖", "rocket": "🚀"}
RANGES = {"all": ("All time", None), "7": ("Last 7 days", 7), "30": ("Last 30 days", 30)}
MAX_SECOND_NUMBER = 12   # multiplication: first number = grade table, second number = 1..this
GRADE_TABLES = {
    1: [1, 2, 3, 10, 11],
    2: [1, 2, 3, 4, 5, 10, 11],
    3: [1, 2, 3, 4, 5, 6, 10, 11],
    4: [2, 3, 4, 5, 6, 7, 10, 11, 12],
    5: list(range(1, 13)),
}
# (full name, username, grade); password is "grade<N>"
SUPERUSERS = [("Miss Islamiyyah", "miss.islamiyyah", 1), ("Mrs Yusuf.SO", "mrs.yusuf.so", 2),
              ("Mrs Yusuf.A", "mrs.yusuf.a", 3), ("Miss Mercy", "miss.mercy", 4),
              ("Master Nuraen", "master.nuraen", 5)]
QUIZ_SECONDS = 60


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    full_name = db.Column(db.String(60))
    grade = db.Column(db.Integer, index=True)
    is_super = db.Column(db.Boolean, default=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    avatar = db.Column(db.String(20))   # key into AVATARS; empty = show the first letter of the username
    attempts = db.relationship("Attempt", backref="user", lazy=True)


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(10), index=True)
    category = db.Column(db.String(30))
    text = db.Column(db.String(300), nullable=False)
    options = db.Column(db.Text, nullable=False)  # JSON list
    answer = db.Column(db.String(100), nullable=False)


class Attempt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    subject = db.Column(db.String(10))
    score = db.Column(db.Integer, default=0)
    attempted = db.Column(db.Integer, default=0)
    duration_s = db.Column(db.Float)
    ip = db.Column(db.String(45))
    user_agent = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    answers = db.relationship("AttemptAnswer", backref="attempt", lazy=True, cascade="all,delete")

    @property
    def accuracy(self):
        return round(100 * self.score / self.attempted) if self.attempted else 0


class AttemptAnswer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("attempt.id"), index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"))
    chosen = db.Column(db.String(100))
    is_correct = db.Column(db.Boolean)
    time_ms = db.Column(db.Integer)
    question = db.relationship("Question")


def seed():
    if Question.query.count() == 0:
        with open(os.path.join(BASE, "data", "questions.json"), encoding="utf-8") as f:
            for q in json.load(f):
                db.session.add(Question(subject=q["subject"], category=q["category"], text=q["text"],
                                        options=json.dumps(q["options"], ensure_ascii=False), answer=q["answer"]))
        db.session.commit()


def seed_mult():
    if Question.query.filter_by(subject="mult").count() == 0:
        rnd = random.Random(7)
        for a in range(1, 13):
            for b in range(1, MAX_SECOND_NUMBER + 1):
                ans, wrong = a * b, set()
                while len(wrong) < 3:
                    w = ans + rnd.choice([-1, 1]) * rnd.choice([a, b, 1, 2, 10, rnd.randint(1, 12)])
                    if w != ans and w > 0: wrong.add(w)
                db.session.add(Question(subject="mult", category=str(a), text=f"{a} × {b} = ?",
                                        options=json.dumps([str(ans)] + [str(w) for w in wrong]), answer=str(ans)))
        db.session.commit()


def seed_supers():
    for name, uname, g in SUPERUSERS:
        if not User.query.filter_by(username=uname).first():
            db.session.add(User(username=uname, full_name=name, email=f"{uname}@school.local", grade=g, is_super=True,
                                password_hash=generate_password_hash(f"grade{g}")))
    db.session.commit()


DB_STATE = {"ready": False, "error": None}


def init_db():
    """Create tables, add new columns, load questions. Runs at start-up, and again on a request if it failed,
    so a database hiccup (e.g. Neon waking up) shows a friendly page and a log line instead of crashing the function."""
    if DB_STATE["ready"]: return True
    try:
        with app.app_context():
            insp = inspect(db.engine)
            if insp.has_table("user") and "grade" not in [c["name"] for c in insp.get_columns("user")]:
                db.drop_all()   # old schema (no grades): reset as agreed
            db.create_all()
            try:   # existing database from before avatars: add the column
                if "avatar" not in [c["name"] for c in inspect(db.engine).get_columns("user")]:
                    db.session.execute(text('ALTER TABLE "user" ADD COLUMN avatar VARCHAR(20)')); db.session.commit()
            except Exception as e:   # e.g. two cold starts racing: the next start retries
                db.session.rollback(); print("avatar migration skipped:", repr(e), flush=True)
            seed(); seed_mult(); seed_supers()
        DB_STATE.update(ready=True, error=None)
    except Exception as e:
        import traceback
        DB_STATE["error"] = type(e).__name__
        print("DATABASE START-UP FAILED:\n" + traceback.format_exc(), flush=True)   # shows up in Vercel > Logs
        try: db.session.remove()
        except Exception: pass
    return DB_STATE["ready"]


init_db()


@app.before_request
def ensure_db():
    if request.path == "/healthz" or init_db(): return None
    if request.path.startswith("/api/"): return jsonify(error="The database is not reachable yet. Try again."), 503
    return _error(503, "We can't reach the database", "This is usually brief. Please reload in a few seconds.")


@app.route("/healthz")
def healthz():
    """Safe status page for debugging a failed deploy (no secrets: only yes/no flags and package versions)."""
    import sys
    from importlib.metadata import version, PackageNotFoundError
    def v(n):
        try: return version(n)
        except PackageNotFoundError: return "missing"
    return jsonify(database_ready=DB_STATE["ready"], database_error=DB_STATE["error"],
                   uses_postgres=DB_URI.startswith("postgresql"), has_DATABASE_URL=bool(os.environ.get("DATABASE_URL")),
                   has_POSTGRES_URL=bool(os.environ.get("POSTGRES_URL")), has_SECRET_KEY=bool(os.environ.get("SECRET_KEY")),
                   on_vercel=bool(os.environ.get("VERCEL")), python=sys.version.split()[0],
                   packages={n: v(n) for n in ("Flask", "Flask-SQLAlchemy", "SQLAlchemy", "psycopg", "psycopg-binary", "reportlab", "Werkzeug")})


def current_user():
    uid = session.get("uid")
    if not uid or not DB_STATE["ready"]: return None   # database down: render the error page without touching it
    return db.session.get(User, uid)


def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify(error="login required"), 401
            return redirect(url_for("login", next=request.path))
        return f(*a, **kw)
    return wrapper


def super_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        u = current_user()
        if not u:
            if request.path.startswith("/api/"):
                return jsonify(error="login required"), 401
            return redirect(url_for("login"))
        if not u.is_super: abort(403)
        return f(*a, **kw)
    return wrapper


def home_for(u):
    return url_for("report" if u.is_super else "dashboard")


# ---------------------------------------------------------------- presentation helpers
def annotate_attempts(attempts):
    """Adds attempt_no and is_pb (beat the previous best for that subject) to each attempt, in place."""
    best, n = {}, defaultdict(int)
    for a in sorted(attempts, key=lambda x: x.id):
        n[a.subject] += 1
        a.attempt_no = n[a.subject]
        prev = best.get(a.subject)
        a.is_pb = prev is not None and a.score > prev
        best[a.subject] = max(prev or 0, a.score)
    return attempts


def week_activity(attempts):
    """Tests per day for the last 7 (UTC) days, oldest first."""
    today = datetime.utcnow().date()
    count = defaultdict(int)
    for a in attempts: count[a.created_at.date()] += 1
    return [dict(date=d, n=count[d]) for d in (today - timedelta(days=i) for i in range(6, -1, -1))]


def achievements(attempts, week):
    atts = list(attempts)
    total = len(atts)
    answered, correct = sum(a.attempted for a in atts), sum(a.score for a in atts)
    best = lambda subj: max((a.score for a in atts if a.subject == subj), default=0)
    best_pct = max((a.accuracy for a in atts if a.attempted >= PERFECT_MIN), default=0)
    most = max((a.attempted for a in atts), default=0)
    acc_all = round(100 * correct / answered) if answered else 0
    days = sum(1 for d in week if d["n"])
    out = []

    def add(key, title, icon, desc, earned, progress):
        out.append(dict(key=key, title=title, icon=icon, desc=desc, earned=bool(earned), progress=progress))

    add("first", "First Quiz", "play", "Complete your first 60-second test.", total >= 1,
        "No tests taken yet")
    add("perfect", "Perfect Score", "target", f"Get every answer right in a test with {PERFECT_MIN} or more answers.",
        best_pct == 100, f"Best accuracy so far: {best_pct}%" if best_pct else f"No test with {PERFECT_MIN}+ answers yet")
    add("speed", "Speed Master", "bolt", f"Answer {SPEED_TARGET} or more questions in one test.",
        most >= SPEED_TARGET, f"Most answers in one test: {most} of {SPEED_TARGET}")
    for subj, title in (("math", "Mathematics Star"), ("english", "English Champion"), ("mult", "Tables Star")):
        add(subj + "_star", title, ICONS[subj], f"Score {STAR_TARGET[subj]} or more correct in a {LABELS[subj]} test.",
            best(subj) >= STAR_TARGET[subj], f"Best {LABELS[subj]} score: {best(subj)} of {STAR_TARGET[subj]}")
    add("consistency", "Consistency Award", "calendar", "Take a test on 3 different days within 7 days.",
        days >= 3, f"Active on {days} of the last 7 days (3 needed)")
    add("pb", "Personal Best", "trend", "Beat your own best score in a subject.",
        any(getattr(a, "is_pb", False) for a in atts), "Beat a previous best score to unlock")
    add("accuracy", "Accuracy Milestone", "check", "Reach 80% accuracy across at least 50 answers.",
        answered >= 50 and acc_all >= 80, f"{acc_all}% accuracy over {answered} of 50 answers" if answered else "No answers recorded yet")
    return out


def board_rows(subject, me, start=None, end=None):
    """Best score per student for one subject (same rules as before; optional date window)."""
    qy = (db.session.query(User.id, User.username, func.max(Attempt.score), func.count(Attempt.id), User.avatar)
          .join(Attempt).filter(Attempt.subject == subject, User.is_super == False))
    if subject == "mult": qy = qy.filter(User.grade == me.grade)   # same tables only
    if start: qy = qy.filter(Attempt.created_at >= start)
    if end: qy = qy.filter(Attempt.created_at < end)
    return qy.group_by(User.id).order_by(func.max(Attempt.score).desc(), User.username).all()


def rank_rows(rows):
    """Competition ranking: equal scores share a rank."""
    out, prev, rank = [], None, 0
    for i, r in enumerate(rows, 1):
        if r[2] != prev: rank, prev = i, r[2]
        out.append(dict(rank=rank, uid=r[0], name=r[1], best=r[2], plays=r[3], avatar=r[4]))
    return out


def spark_points(values, w=300, h=72, pad=6):
    top = max(max(values), 1) if values else 1
    n = len(values)
    return [(round(pad + (w - 2 * pad) * (i / (n - 1) if n > 1 else .5), 1),
             round(h - pad - (h - 2 * pad) * v / top, 1)) for i, v in enumerate(values)]


def heat_band(acc, n=1):
    if not n: return "none"
    return "h4" if acc >= 85 else "h3" if acc >= 70 else "h2" if acc >= 50 else "h1"


def streak_info(attempts):
    """Consecutive UTC days with at least one test. Today not played yet? Yesterday's run still counts."""
    have = {a.created_at.date() for a in attempts}
    best = run = 0; prev = None
    for d in sorted(have):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run); prev = d
    today = datetime.utcnow().date()
    cur, d = 0, today if today in have else today - timedelta(days=1)
    while d in have: cur += 1; d -= timedelta(days=1)
    return dict(current=cur, best=best, today=today in have)


def goal_info(attempts, day=None):
    day = day or datetime.utcnow().date()
    n = sum(1 for a in attempts if a.created_at.date() == day)
    return dict(done=n, goal=DAILY_GOAL, pct=min(100, round(100 * n / DAILY_GOAL)), met=n >= DAILY_GOAL)


def xp_of(attempts):
    return sum(a.score * XP_PER_CORRECT + XP_PER_TEST for a in attempts)


def level_info(xp):
    idx = max(i for i, (floor, _) in enumerate(LEVELS) if xp >= floor)
    floor, name = LEVELS[idx]
    nxt = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None
    return dict(level=idx + 1, name=name, xp=xp, max=not nxt, next_name=nxt[1] if nxt else None,
                to_next=(nxt[0] - xp) if nxt else 0, pct=100 if not nxt else round(100 * (xp - floor) / (nxt[0] - floor)))


app.jinja_env.globals.update(spark_points=spark_points, heat_band=heat_band)


@app.context_processor
def inject():
    return dict(user=current_user(), SUBJECTS=SUBJECTS, ICONS=ICONS, LABELS=LABELS, AVATARS=AVATARS)


@app.route("/")
def index():
    u = current_user()
    return redirect(home_for(u) if u else url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        e = request.form.get("email", "").strip().lower()
        p = request.form.get("password", "")
        g = request.form.get("grade", "")
        if not (3 <= len(u) <= 20) or not u.replace("_", "").isalnum():
            flash("Username must be 3-20 letters/numbers/underscores.")
        elif "@" not in e or "." not in e:
            flash("Enter a valid email.")
        elif g not in ("1", "2", "3", "4", "5"):
            flash("Please choose your grade.")
        elif len(p) < 6:
            flash("Password must be at least 6 characters.")
        elif User.query.filter((func.lower(User.username) == u.lower()) | (User.email == e)).first():
            flash("Username or email already taken.")
        else:
            usr = User(username=u, email=e, grade=int(g), is_super=False, password_hash=generate_password_hash(p), last_login=datetime.utcnow())
            db.session.add(usr); db.session.commit()
            session.clear(); session["uid"] = usr.id
            session.permanent = request.form.get("remember") == "on"   # remember me: 30-day cookie, else ends with the browser
            return redirect(url_for("dashboard"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        ident = request.form.get("username", "").strip().lower()
        usr = User.query.filter((func.lower(User.username) == ident) | (User.email == ident)).first()
        if usr and check_password_hash(usr.password_hash, request.form.get("password", "")):
            usr.last_login = datetime.utcnow(); db.session.commit()
            session.clear(); session["uid"] = usr.id
            nxt = request.args.get("next", "")
            if nxt.startswith("/") and not nxt.startswith("//") and not (usr.is_super and nxt.startswith("/dashboard")):
                return redirect(nxt)
            return redirect(home_for(usr))
        flash("Invalid username or password.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    u = current_user()
    if u.is_super: return redirect(url_for("report"))
    attempts = Attempt.query.filter_by(user_id=u.id).order_by(Attempt.created_at.desc()).all()
    annotate_attempts(attempts)
    stats = {}
    for s in SUBJECTS:
        a = [x for x in attempts if x.subject == s]
        stats[s] = dict(count=len(a), best=max((x.score for x in a), default=0),
                        avg=round(sum(x.score for x in a) / len(a), 1) if a else 0)
    week = week_activity(attempts)
    answered, correct = sum(a.attempted for a in attempts), sum(a.score for a in attempts)
    standing = {}
    for s in SUBJECTS:
        rows = rank_rows(board_rows(s, u))
        mine = next((r for r in rows if r["uid"] == u.id), None)
        standing[s] = dict(rank=mine["rank"], of=len(rows)) if mine else None
    return render_template("dashboard.html", attempts=attempts[:8], stats=stats, tables=GRADE_TABLES[u.grade],
                           week=week, week_total=sum(d["n"] for d in week), week_days=sum(1 for d in week if d["n"]),
                           total=len(attempts), accuracy=round(100 * correct / answered) if answered else None,
                           standing=standing, achievements=achievements(attempts, week),
                           streak=streak_info(attempts), goal=goal_info(attempts), level=level_info(xp_of(attempts)))


@app.route("/quiz/<subject>")
@login_required
def quiz(subject):
    u = current_user()
    if subject not in SUBJECTS: abort(404)
    if u.is_super: return redirect(url_for("report"))
    return render_template("quiz.html", subject=subject, seconds=QUIZ_SECONDS, tables=GRADE_TABLES[u.grade])


@app.route("/api/questions/<subject>")
@login_required
def api_questions(subject):
    """Shuffled questions (unseen-by-this-user first). Correct answers are NOT sent."""
    if subject not in SUBJECTS: abort(404)
    uid = session["uid"]
    me = current_user()
    if me.is_super: return jsonify(error="superusers cannot take tests"), 403
    seen = {r[0] for r in db.session.query(AttemptAnswer.question_id).join(Attempt).filter(Attempt.user_id == uid)}
    q = Question.query.filter_by(subject=subject)
    if subject == "mult":   # only this grade's tables (first number); second number 1..12
        q = q.filter(Question.category.in_([str(t) for t in GRADE_TABLES[me.grade]]))
    qs = q.all()
    random.shuffle(qs)
    qs.sort(key=lambda q: q.id in seen)  # stable sort: unseen first, each group still shuffled
    out = []
    for q in qs[:150]:
        o = json.loads(q.options); random.shuffle(o)
        out.append(dict(id=q.id, text=q.text, options=o))
    session["quiz"] = dict(subject=subject, start=time.time(), ids=[q["id"] for q in out])
    return jsonify(questions=out, seconds=QUIZ_SECONDS)


@app.route("/api/quiz/begin", methods=["POST"])
@login_required
def api_quiz_begin():
    """The 3-2-1 countdown has ended: the server's clock for this test starts now."""
    qz = session.get("quiz")
    if not qz: return jsonify(error="No active quiz."), 400
    qz["start"] = time.time(); session["quiz"] = qz
    return jsonify(ok=True)


@app.route("/api/submit", methods=["POST"])
@login_required
def api_submit():
    qz = session.pop("quiz", None)
    if not qz: return jsonify(error="No active quiz."), 400
    elapsed = min(time.time() - qz["start"], QUIZ_SECONDS + 5)
    data = request.get_json(silent=True) or {}
    allowed, seen_ids = set(qz["ids"]), set()
    qmap = {q.id: q for q in Question.query.filter(Question.id.in_(allowed)).all()}
    att = Attempt(user_id=session["uid"], subject=qz["subject"], score=0, attempted=0, duration_s=round(elapsed, 1),
                  ip=request.remote_addr, user_agent=(request.user_agent.string or "")[:200])
    db.session.add(att)
    for a in data.get("answers", []):
        qid = a.get("id")
        if qid not in allowed or qid in seen_ids: continue
        seen_ids.add(qid)
        q = qmap[qid]; chosen = str(a.get("choice", ""))[:100]
        ok = chosen == q.answer
        att.score += int(ok); att.attempted += 1
        att.answers.append(AttemptAnswer(question_id=qid, chosen=chosen, is_correct=ok,
                                         time_ms=max(0, min(int(a.get("ms", 0) or 0), 120000))))
    db.session.commit()
    return jsonify(attempt_id=att.id, score=att.score, attempted=att.attempted)


@app.route("/attempt/<int:aid>")
@login_required
def attempt(aid):
    att = db.session.get(Attempt, aid)
    me = current_user()
    ok = att and (att.user_id == me.id or (me.is_super and att.user.grade == me.grade and not att.user.is_super))
    if not ok: abort(404)
    same = Attempt.query.filter_by(user_id=att.user_id, subject=att.subject).all()
    prev = [a for a in same if a.id < att.id]
    prev_best = max((a.score for a in prev), default=None)
    ms = [r.time_ms for r in att.answers if r.time_ms]
    mine, is_pb = att.user_id == me.id, prev_best is not None and att.score > prev_best
    extra = {}
    if mine:
        upto = [a for a in Attempt.query.filter_by(user_id=me.id).all() if a.id <= att.id]
        lv0, lv1 = level_info(xp_of([a for a in upto if a.id < att.id])), level_info(xp_of(upto))
        fresh = (datetime.utcnow() - att.created_at).total_seconds() < 180   # just finished: celebrate once, not on later visits
        perfect = att.attempted >= PERFECT_MIN and att.score == att.attempted
        extra = dict(fresh=fresh, level=lv1, level_up=lv1["level"] > lv0["level"], perfect=perfect,
                     xp_gain=att.score * XP_PER_CORRECT + XP_PER_TEST, goal=goal_info(upto, att.created_at.date()),
                     celebrate=fresh and att.score > 0 and (is_pb or perfect or not prev or lv1["level"] > lv0["level"]))
    return render_template("result.html", att=att, mine=mine, first=not prev, prev_best=prev_best, is_pb=is_pb,
                           avg_sec=round(sum(ms) / len(ms) / 1000, 1) if ms else None,
                           subj_avg=round(sum(a.score for a in same) / len(same), 1), n_wrong=att.attempted - att.score, **extra)


@app.route("/leaderboard")
@login_required
def leaderboard():
    me = current_user()
    subject = request.args.get("subject", "math")
    if subject not in SUBJECTS: subject = "math"
    period = request.args.get("period", "all")
    if period not in ("all", "week", "month"): period = "all"
    now = datetime.utcnow()
    start = {"week": now - timedelta(days=7), "month": now - timedelta(days=30)}.get(period)
    rows = rank_rows(board_rows(subject, me, start=start))
    movement = False
    if period == "all":   # rank movement = rank now vs. rank using only attempts older than 7 days
        before = rank_rows(board_rows(subject, me, end=now - timedelta(days=7)))
        if before:
            movement, old = True, {r["uid"]: r["rank"] for r in before}
            for r in rows: r["move"] = (old[r["uid"]] - r["rank"]) if r["uid"] in old else None
    mine = next((r for r in rows if r["uid"] == me.id and not me.is_super), None)
    top = rows[:10]
    return render_template("leaderboard.html", subject=subject, period=period, rows=top, total=len(rows),
                           mine=mine if mine and mine not in top else None, movement=movement)


@app.route("/export.csv")
@login_required
def export():
    rows = (AttemptAnswer.query.join(Attempt).filter(Attempt.user_id == session["uid"])
            .order_by(Attempt.created_at).all())
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["attempt_id", "date_utc", "subject", "question", "your_answer", "correct_answer", "correct", "time_ms"])
    for r in rows:
        w.writerow([r.attempt_id, r.attempt.created_at.isoformat(), r.attempt.subject, r.question.text,
                    r.chosen, r.question.answer, int(r.is_correct), r.time_ms])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=my_60_seconds_data.csv"})


# ---------------------------------------------------------------- teacher reports
def class_students(me):
    return User.query.filter_by(grade=me.grade, is_super=False).order_by(User.username).all()


def student_stats(u, since=None):
    atts = sorted(u.attempts, key=lambda a: a.created_at)
    if since: atts = [a for a in atts if a.created_at >= since]
    out = dict(user=u, attempts=len(atts), last=atts[-1].created_at if atts else None, subjects={})
    stamps = [a.created_at for a in u.attempts]   # inactivity ignores the date-range filter: it always looks at the latest test ever
    last_any = max(stamps) if stamps else None
    idle = (datetime.utcnow() - (last_any or u.created_at or datetime.utcnow())).days   # never played: counts from sign-up
    out.update(last_any=last_any, never=last_any is None, idle_days=idle, inactive=idle >= INACTIVE_DAYS)
    for s in SUBJECTS:
        a = [x for x in atts if x.subject == s]
        tot, ok = sum(x.attempted for x in a), sum(x.score for x in a)
        ms = [r.time_ms for x in a for r in x.answers if r.time_ms]
        out["subjects"][s] = dict(count=len(a), total=sum(x.score for x in a), best=max((x.score for x in a), default=0),
            avg=round(sum(x.score for x in a) / len(a), 1) if a else 0,
            acc=round(100 * ok / tot) if tot else 0, answered=tot,
            avg_sec=round(sum(ms) / len(ms) / 1000, 1) if ms else 0,
            minutes=round(sum(x.duration_s or 0 for x in a) / 60, 1), trend=[x.score for x in a[-5:]])
    t = defaultdict(lambda: [0, 0])
    for x in atts:
        if x.subject == "mult":
            for r in x.answers:
                t[int(r.question.category)][0] += 1; t[int(r.question.category)][1] += int(r.is_correct)
    out["tables"] = {k: dict(n=v[0], acc=round(100 * v[1] / v[0])) for k, v in sorted(t.items())}
    weak = sorted((v["acc"], k) for k, v in out["tables"].items() if v["n"] >= 3 and v["acc"] < 80)[:3]
    out["weak"] = [k for _, k in weak]
    return out


@app.route("/report")
@super_required
def report():
    me = current_user()
    rng = request.args.get("range", "all")
    if rng not in RANGES: rng = "all"
    subj = request.args.get("subject", "")
    if subj not in SUBJECTS: subj = ""
    only_idle = request.args.get("inactive") == "1"
    days = RANGES[rng][1]
    since = datetime.utcnow() - timedelta(days=days) if days else None
    rows = [student_stats(u, since) for u in class_students(me)]
    summary = {}
    for s in SUBJECTS:
        n = sum(r["subjects"][s]["count"] for r in rows)
        tot = sum(r["subjects"][s]["total"] for r in rows)
        ans = sum(r["subjects"][s]["answered"] for r in rows)
        summary[s] = dict(count=n, avg=round(tot / n, 1) if n else None, acc=round(100 * tot / ans) if ans else None)
    T = sum(r["subjects"][s]["total"] for r in rows for s in SUBJECTS)
    A = sum(r["subjects"][s]["answered"] for r in rows for s in SUBJECTS)
    overview = dict(students=len(rows), active=sum(1 for r in rows if r["attempts"]),
                    attempts=sum(r["attempts"] for r in rows), acc=round(100 * T / A) if A else None)
    idle_rows = sorted((r for r in rows if r["inactive"]), key=lambda r: -r["idle_days"])
    return render_template("report.html", rows=idle_rows if only_idle else rows, idle_rows=idle_rows, only_idle=only_idle,
                           idle_limit=INACTIVE_DAYS, grade=me.grade, tables=GRADE_TABLES[me.grade], overview=overview,
                           summary=summary, rng=rng, subj=subj, ranges=RANGES, shown=[subj] if subj else list(SUBJECTS),
                           nfilters=(rng != "all") + bool(subj) + only_idle)


@app.route("/report/student/<int:uid>")
@super_required
def report_student(uid):
    me, u = current_user(), db.session.get(User, uid)
    if not u or u.is_super or u.grade != me.grade: abort(404)
    atts = annotate_attempts(sorted(u.attempts, key=lambda a: a.created_at, reverse=True))
    series = {s: [a.score for a in reversed(atts) if a.subject == s] for s in SUBJECTS}
    miss = {}
    for a in atts:
        for r in a.answers:
            m = miss.setdefault(r.question_id, [0, 0, r.question])
            m[0] += 1; m[1] += int(not r.is_correct)
    missed = [dict(seen=m[0], wrong=m[1], text=m[2].text, answer=m[2].answer, subject=m[2].subject)
              for m in sorted((m for m in miss.values() if m[1]), key=lambda m: (-m[1], -m[0]))[:8]]
    return render_template("student.html", st=student_stats(u), atts=atts, grade=me.grade, series=series,
                           missed=missed, tables=GRADE_TABLES[me.grade])


def _student_for(me, uid):
    u = db.session.get(User, uid)
    if not u or u.is_super or u.grade != me.grade: abort(404)
    return u


@app.route("/report.csv")
@super_required
def report_csv():
    me = current_user(); buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["grade", "student", "email", "joined_utc", "subject", "attempts", "best_score", "avg_score",
                "accuracy_pct", "questions_answered", "avg_sec_per_question", "minutes_practised",
                "last_5_scores", "weak_tables(mult)", "last_active_utc"])
    for st in [student_stats(u) for u in class_students(me)]:
        u = st["user"]
        for s, d in st["subjects"].items():
            w.writerow([u.grade, u.username, u.email, u.created_at.strftime("%Y-%m-%d"), SUBJECTS[s], d["count"],
                        d["best"], d["avg"], d["acc"], d["answered"], d["avg_sec"], d["minutes"],
                        " ".join(map(str, d["trend"])), " ".join(map(str, st["weak"])) if s == "mult" else "",
                        st["last"].strftime("%Y-%m-%d %H:%M") if st["last"] else ""])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=grade{me.grade}_report.csv"})


@app.route("/report/attempts.csv")
@super_required
def report_attempts_csv():
    me = current_user(); buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["student", "attempt_id", "date_utc", "subject", "score", "answered", "accuracy_pct", "duration_s"])
    for u in class_students(me):
        for a in sorted(u.attempts, key=lambda a: a.created_at):
            w.writerow([u.username, a.id, a.created_at.strftime("%Y-%m-%d %H:%M"), SUBJECTS[a.subject],
                        a.score, a.attempted, a.accuracy, a.duration_s])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=grade{me.grade}_all_attempts.csv"})


def build_pdf(me, students):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak
    buf = io.BytesIO(); st_ = getSampleStyleSheet()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30)
    el = [Paragraph(f"60 Seconds of Fame - Grade {me.grade} Report", st_["Title"]),
          Paragraph(f"Teacher: {me.full_name} | Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC | "
                    f"Students: {len(students)} | Multiplication tables: {', '.join(map(str, GRADE_TABLES[me.grade]))}", st_["Normal"]),
          Spacer(1, 12)]
    head = ["Student", "Subject", "Plays", "Best", "Avg", "Accuracy", "Sec/Q", "Mins", "Last 5 scores"]
    data = [head]
    for stt in students:
        for i, (s, d) in enumerate(stt["subjects"].items()):
            data.append([stt["user"].username if i == 0 else "", SUBJECTS[s], d["count"], d["best"], d["avg"],
                         f"{d['acc']}%", d["avg_sec"], d["minutes"], " ".join(map(str, d["trend"])) or "-"])
    tb = Table(data, repeatRows=1)
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f59e0b")), ("FONTSIZE", (0, 0), (-1, -1), 8),
                            ("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [tb, Spacer(1, 14), Paragraph("Multiplication - weak tables (accuracy below 80%, min. 3 answers)", st_["Heading3"])]
    for stt in students:
        tabs = ", ".join(f"x{k} ({v['acc']}%)" for k, v in stt["tables"].items() if k in stt["weak"]) or "none flagged"
        el.append(Paragraph(f"<b>{stt['user'].username}</b>: {tabs}", st_["Normal"]))
    doc.build(el); buf.seek(0)
    return buf


@app.route("/report.pdf")
@super_required
def report_pdf():
    me = current_user()
    buf = build_pdf(me, [student_stats(u) for u in class_students(me)])
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=grade{me.grade}_report.pdf"})


@app.route("/report/student/<int:uid>.pdf")
@super_required
def report_student_pdf(uid):
    me = current_user(); u = _student_for(me, uid)
    return Response(build_pdf(me, [student_stats(u)]).getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename={u.username}_report.pdf"})


# ---------------------------------------------------------------- results, profile, JSON for the report UI, errors
@app.route("/results")
@login_required
def results():
    u = current_user()
    if u.is_super: return redirect(url_for("report"))
    subject = request.args.get("subject", "")
    if subject not in SUBJECTS: subject = ""
    allatts = annotate_attempts(Attempt.query.filter_by(user_id=u.id).order_by(Attempt.created_at.desc()).all())
    counts = {s: sum(1 for a in allatts if a.subject == s) for s in SUBJECTS}
    shown = [a for a in allatts if not subject or a.subject == subject]
    return render_template("results.html", attempts=shown[:200], total=len(allatts), counts=counts,
                           subject=subject, more=max(0, len(shown) - 200))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    u = current_user()
    if request.method == "POST":
        cur, new, conf = (request.form.get(k, "") for k in ("current_password", "new_password", "confirm_password"))
        if not check_password_hash(u.password_hash, cur): flash("Current password is incorrect.")
        elif len(new) < 6: flash("New password must be at least 6 characters.")
        elif new != conf: flash("New passwords do not match.")
        else:
            u.password_hash = generate_password_hash(new); db.session.commit()
            flash("Password updated.", "success")
            return redirect(url_for("profile"))
    atts = Attempt.query.filter_by(user_id=u.id).all()
    answered, correct = sum(a.attempted for a in atts), sum(a.score for a in atts)
    return render_template("profile.html", total=len(atts), accuracy=round(100 * correct / answered) if answered else None,
                           level=None if u.is_super else level_info(xp_of(atts)))


@app.route("/profile/avatar", methods=["POST"])
@login_required
def set_avatar():
    u = current_user()
    key = request.form.get("avatar", "")
    if key and key not in AVATARS:
        flash("Please choose one of the avatars.")
    else:
        u.avatar = key or None   # empty = back to the first letter of the username
        db.session.commit()
        flash("Avatar updated.", "success")
    return redirect(url_for("profile"))


@app.route("/api/report/students")
@super_required
def api_report_students():
    me = current_user()
    q = (request.args.get("q") or "").strip().lower()
    hits = [u for u in class_students(me) if q and (q in u.username.lower() or q in (u.email or "").lower())]
    return jsonify(total=len(hits), results=[dict(id=u.id, username=u.username, email=u.email, attempts=len(u.attempts))
                                             for u in hits[:8]])


@app.route("/api/report/student/<int:uid>")
@super_required
def api_report_student(uid):
    me = current_user(); u = _student_for(me, uid)
    st = student_stats(u)
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ") if d else None
    recent = sorted(u.attempts, key=lambda a: a.created_at, reverse=True)[:5]
    return jsonify(id=u.id, username=u.username, email=u.email, grade=u.grade, joined=iso(u.created_at),
                   last=iso(st["last"]), attempts=st["attempts"], weak=st["weak"],
                   inactive=st["inactive"], never=st["never"], idle_days=st["idle_days"],
                   subjects=[dict(key=k, label=LABELS[k], **{f: d[f] for f in ("count", "best", "avg", "acc")})
                             for k, d in st["subjects"].items()],
                   recent=[dict(id=a.id, subject=LABELS[a.subject], score=a.score, attempted=a.attempted,
                                accuracy=a.accuracy, at=iso(a.created_at), url=url_for("attempt", aid=a.id)) for a in recent],
                   urls=dict(full=url_for("report_student", uid=u.id), pdf=url_for("report_student_pdf", uid=u.id),
                             delete=url_for("delete_student", uid=u.id)))


# ---------------------------------------------------------------- clear data (always behind a confirmation)
def _clear_attempts(uid):
    n = 0
    for a in Attempt.query.filter_by(user_id=uid).all():   # answers are removed by the relationship cascade
        db.session.delete(a); n += 1
    db.session.commit()
    return n


@app.route("/profile/clear-data", methods=["POST"])
@login_required
def clear_my_data():
    u = current_user()
    if u.is_super: abort(403)
    if request.form.get("confirm") != "yes":
        flash("Nothing was deleted. Please confirm first.")
        return redirect(url_for("profile"))
    n = _clear_attempts(u.id)
    flash(f"Deleted {n} test{'' if n == 1 else 's'}. You can start fresh.", "success")
    return redirect(url_for("profile"))


@app.route("/report/student/<int:uid>/clear", methods=["POST"])
@super_required
def clear_student_data(uid):
    u = _student_for(current_user(), uid)
    if request.form.get("confirm") != "yes":
        flash("Nothing was deleted. Please confirm first.")
        return redirect(url_for("report_student", uid=u.id))
    n = _clear_attempts(u.id)
    flash(f"Deleted {n} test{'' if n == 1 else 's'} for {u.username}.", "success")
    return redirect(url_for("report_student", uid=u.id))


@app.route("/report/student/<int:uid>/delete", methods=["POST"])
@super_required
def delete_student(uid):
    """Remove a student account (e.g. one the teacher doesn't recognise) together with its tests."""
    u = _student_for(current_user(), uid)   # same-class students only; teacher accounts can't be removed
    if request.form.get("confirm") != "yes":
        flash("Nothing was deleted. Please confirm first.")
        return redirect(url_for("report_student", uid=u.id))
    name = u.username
    _clear_attempts(u.id)
    db.session.delete(u); db.session.commit()
    flash(f"Account {name} was removed.", "success")
    return redirect(url_for("report") + "#students")


def _error(code, title, text):
    if request.path.startswith("/api/"): return jsonify(error=title), code
    return render_template("error.html", code=code, title=title, text=text), code


@app.errorhandler(403)
def err403(e): return _error(403, "This page isn't available to you", "Your account doesn't have access to this page.")


@app.errorhandler(404)
def err404(e): return _error(404, "We couldn't find that page", "The link may be out of date, or the page may have moved.")


@app.errorhandler(500)
def err500(e):
    db.session.rollback()
    return _error(500, "Something went wrong on our side", "Your data is safe. Please try again in a moment.")


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="0.0.0.0", port=5000)
