import click
import re
import contextvars
import os, json, random, csv, io, time, string, secrets, hmac, hashlib, urllib.request
from xml.sax.saxutils import escape as xml_escape
from datetime import datetime, timedelta, date
from functools import wraps
from flask import (Flask, send_from_directory, g, has_request_context, render_template, request, redirect, url_for, session,
                   jsonify, flash, Response, abort)
from flask_sqlalchemy import SQLAlchemy
from collections import defaultdict
from sqlalchemy import func, inspect, insert, text, case, or_
from sqlalchemy import event, create_engine
from sqlalchemy.orm import joinedload, selectinload, Session as _OrmSession
from werkzeug.security import generate_password_hash, check_password_hash
from question_bank import get_questions, GRADES   # per-grade English, Math and Science: get_grade<N>_<subject>

BASE = os.path.dirname(os.path.abspath(__file__))


def _normalise(url):
    if url.startswith("postgres://"): url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"): url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _db_uri():
    """DATABASE_URL (Neon/Postgres) when set, otherwise the local SQLite file."""
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    return _normalise(url) if url else "sqlite:///" + os.path.join(BASE, "sixty.db")


DB_URI = _db_uri()
# Optional row-level security (see sql/rls.sql): the app then connects as a restricted role that cannot change tables, so table
# changes (create/alter at start-up) use ADMIN_DATABASE_URL, the owner connection, which is never used for normal requests.
ADMIN_URI = _normalise(os.environ["ADMIN_DATABASE_URL"]) if os.environ.get("ADMIN_DATABASE_URL") else None
RLS_ON = os.environ.get("ENABLE_RLS") == "1" and DB_URI.startswith("postgresql")
app = Flask(__name__)
# The secret key signs every login cookie. On Vercel it MUST come from the SECRET_KEY environment variable:
# refusing to start is safer than running with a key that anyone who reads the code could use to forge a login.
_SECRET = os.environ.get("SECRET_KEY", "")
if os.environ.get("VERCEL") and (len(_SECRET) < 24 or _SECRET in ("change-me-in-production", "dev-only-secret-change-me")):
    raise RuntimeError("SECRET_KEY is missing or too weak. In Vercel go to Settings > Environment Variables and add SECRET_KEY "
                       "with a long random value (24+ characters, e.g. from `python -c \"import secrets; print(secrets.token_urlsafe(48))\"`).")
_SECRET = _SECRET or "dev-only-secret-change-me"   # local development only
app.config.update(
    CSRF_ENABLED=True,
    MAX_CONTENT_LENGTH=1024 * 1024,   # nothing here legitimately sends more than a few KB; bigger requests are refused with 413
    SECRET_KEY=_SECRET,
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
SUBJECTS = {"english": "English", "math": "Math", "science": "Basic Science", "mult": "Multiplication"}
LABELS = {"english": "English", "math": "Mathematics", "science": "Basic Science", "mult": "Multiplication"}   # UI labels (SUBJECTS stays as-is for exports)
ICONS = {"english": "book", "math": "calc", "science": "flask", "mult": "times"}
BANK_SUBJECTS = ("english", "math", "science")   # subjects whose questions come from question_bank.py, one set per grade                       # names in the SVG icon sprite
# Achievement thresholds (all achievements are computed from saved attempts, nothing is stored separately)
STAR_TARGET = {"math": 15, "english": 12, "science": 10, "mult": 15}   # best score needed for each subject badge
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
PRACTICE_ROUND = 10      # questions in one practice round
WEAK_BELOW, WEAK_MIN = 70, 4   # a topic is "weak" under 70% accuracy after at least 4 answers
STREAK_TARGET = 3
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
    class_id = db.Column(db.Integer, index=True)   # optional class group (pupils). No foreign key on purpose: user<->classroom would be a circular
    #   dependency that breaks create_all() on a brand-new Postgres database; the app nulls it when a class is deleted.
    must_change_password = db.Column(db.Boolean, default=False)   # set when a teacher issues a temporary password
    archived = db.Column(db.Boolean, default=False)               # left the school (Grade 5 year-end): hidden, cannot sign in
    avatar = db.Column(db.String(20))   # key into AVATARS; empty = show the first letter of the username
    attempts = db.relationship("Attempt", backref="user", lazy=True)


class Classroom(db.Model):
    """A teacher's group of pupils inside one grade (e.g. 'Grade 3 Gold'). Pupils join with the code."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(40), nullable=False)
    code = db.Column(db.String(8), unique=True, nullable=False)
    grade = db.Column(db.Integer, index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(10), index=True)
    grade = db.Column(db.Integer, index=True)   # English/Math: the grade the question is for. Empty on older questions and on multiplication.
    category = db.Column(db.String(30))
    text = db.Column(db.String(300), nullable=False)
    options = db.Column(db.Text, nullable=False)  # JSON list
    answer = db.Column(db.String(100), nullable=False)
    active = db.Column(db.Boolean, default=True)   # teachers can hide a question without deleting it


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


class PracticeAnswer(db.Model):
    """Answers from practice mode and the question of the day. Never ranked; they feed weak topics and streaks."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"))
    kind = db.Column(db.String(10), default="practice")   # "practice" or "qotd"
    chosen = db.Column(db.String(100))
    is_correct = db.Column(db.Boolean)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    question = db.relationship("Question")


# record of what teachers did (delete a pupil, reset a password, hide a question ...). Rows are only ever added.
class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    grade = db.Column(db.Integer, index=True)
    actor_id = db.Column(db.Integer)            # plain integer: the record must outlive the account
    actor_name = db.Column(db.String(80))
    action = db.Column(db.String(40))
    detail = db.Column(db.String(300))


def audit(action, detail=""):
    """Add one line to the audit log in the CURRENT transaction (so it is saved or undone together with the change itself).
    Never put passwords in `detail`."""
    me = current_user()
    db.session.add(AuditLog(grade=me.grade if me else None, actor_id=me.id if me else None,
                            actor_name=me.username if me else "system", action=action, detail=(detail or "")[:300]))


# sign-in lockout records (see login_locked_minutes)
class LoginFailure(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), index=True)   # what was typed, lower-case (also for names that don't exist)
    ip = db.Column(db.String(64), index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class AppMeta(db.Model):
    """Tiny key/value table. 'init_signature' lets a cold start skip the table checks and seeding when nothing has changed."""
    key = db.Column(db.String(40), primary_key=True)
    value = db.Column(db.String(80))


class Assignment(db.Model):
    """Homework: 'do a <subject> test and score at least <min_score>' for a grade (or one class) by a due date."""
    id = db.Column(db.Integer, primary_key=True)
    grade = db.Column(db.Integer, index=True)
    class_id = db.Column(db.Integer, db.ForeignKey("classroom.id"))
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    subject = db.Column(db.String(10), nullable=False)
    title = db.Column(db.String(60), nullable=False)
    note = db.Column(db.String(200))
    min_score = db.Column(db.Integer, default=0)
    due = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Announcement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    grade = db.Column(db.Integer, index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    text = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class WeeklyGoal(db.Model):
    """Shared class target: correct answers (tests + practice) by the whole grade each week (Monday to Sunday, UTC)."""
    grade = db.Column(db.Integer, primary_key=True)
    target = db.Column(db.Integer, nullable=False)


def live():
    """SQL filter: questions that are not hidden (older rows have no value, which counts as visible)."""
    return or_(Question.active.is_(None), Question.active == True)  # noqa: E712


def migrate_columns(engine=None):
    """Older databases miss columns added later: add them in place (keeps every saved attempt and answer)."""
    engine = engine or db.engine
    insp = inspect(engine)
    todo = [("question", "grade", "INTEGER"), ("question", "active", "BOOLEAN DEFAULT TRUE"),
            ("user", "class_id", "INTEGER"), ("user", "must_change_password", "BOOLEAN DEFAULT FALSE"),
            ("user", "archived", "BOOLEAN DEFAULT FALSE"), ("user", "avatar", "VARCHAR(20)")]
    with engine.begin() as conn:
        for table, col, ddl in todo:
            if insp.has_table(table) and col not in [c["name"] for c in insp.get_columns(table)]:
                conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN {col} {ddl}'))
        if insp.has_table("question"):
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_question_grade ON question (grade)"))


def seed():
    """English, Math and Science come from question_bank.py, one set per grade.
    An empty grade/subject gets its whole set. A grade/subject that already has questions only gets topics it is missing
    (for example new reading questions), so a teacher's edits and hidden questions are never overwritten or duplicated.
    Older ungraded questions stay so past attempts still show, but are never served."""
    todo = []
    for subject in BANK_SUBJECTS:
        for g in GRADES:
            have = {r[0] for r in db.session.query(Question.category).filter_by(subject=subject, grade=g).distinct()}
            rows = [dict(subject=subject, grade=g, category=q["category"], text=q["text"],
                         options=json.dumps(q["options"], ensure_ascii=False), answer=q["answer"])
                    for q in get_questions(g, subject) if q["category"] not in have]
            todo += rows
    if todo:
        if RLS_ON and ADMIN_URI:
            # the restricted app role has no policy to add questions in 'system' mode, so the owner connection does the bulk insert
            eng = create_engine(ADMIN_URI, connect_args={"prepare_threshold": None})
            try:
                with eng.begin() as conn: conn.execute(insert(Question), todo)
            finally: eng.dispose()
        else:
            db.session.execute(insert(Question), todo)   # one bulk insert: fast enough for a serverless cold start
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


def restore_default_teacher_passwords():
    """ONE-TIME repair: an earlier version replaced the teachers' starting passwords with random ones. This puts every teacher back
    on grade<N> once (they are then asked to choose their own at first sign-in). It is recorded in app_meta and never runs again,
    so after that nothing in the app changes a teacher's password except the teacher."""
    if db.session.get(AppMeta, "teacher_pw_restore"): return
    for t in User.query.filter_by(is_super=True).all():
        t.password_hash = generate_password_hash(f"grade{t.grade}")
    db.session.add(AppMeta(key="teacher_pw_restore", value="done"))
    db.session.commit()


def _init_signature():
    """Changes whenever the models, the question bank or the seed settings change (so it needs no manual version number)."""
    cols = ";".join(f"{t.name}:{','.join(c.name for c in t.columns)}" for t in sorted(db.metadata.sorted_tables, key=lambda t: t.name))
    with open(os.path.join(BASE, "question_bank.py"), "rb") as f: bank = hashlib.md5(f.read()).hexdigest()
    return hashlib.md5(f"{cols}|{bank}|{SUPERUSERS}|{GRADE_TABLES}|{MAX_SECOND_NUMBER}|restore-defaults-v1|xp-rank-v1".encode()).hexdigest()


_STARTUP = contextvars.ContextVar("startup", default=False)   # True while init_database runs (even inside the first request)


def init_database():
    tok = _STARTUP.set(True)
    try: return _init_database()
    finally: _STARTUP.reset(tok)


def _init_database():
    """Create tables, add missing columns, load questions, create teachers. On a normal cold start (nothing changed since the
    last start) this is ONE query instead of dozens, which matters on serverless where every cold start pays for it."""
    sig = _init_signature()
    try:
        row = db.session.get(AppMeta, "init_signature")
        if row and row.value == sig: return
    except Exception:
        db.session.rollback()   # first run or an older database without the meta table: do the full set-up below
    eng = create_engine(ADMIN_URI, connect_args={"prepare_threshold": None}) if ADMIN_URI else db.engine   # table changes need the owner connection when RLS is on
    try:
        insp = inspect(eng)
        if insp.has_table("user") and "grade" not in [c["name"] for c in insp.get_columns("user")]:
            db.metadata.drop_all(eng)   # old schema (no grades): reset as agreed
        db.metadata.create_all(eng)
        migrate_columns(eng)
        if RLS_ON and ADMIN_URI and eng.dialect.name == "postgresql":
            with eng.begin() as conn: conn.exec_driver_sql(XP_FUNCTION_SQL)   # school-wide XP ranking (names and XP only), see XP_RANK_SQL
    finally:
        if eng is not db.engine: eng.dispose()
    seed(); seed_mult(); seed_supers(); restore_default_teacher_passwords()
    row = db.session.get(AppMeta, "init_signature")
    if row: row.value = sig
    else: db.session.add(AppMeta(key="init_signature", value=sig))
    db.session.commit()


if RLS_ON:
    @event.listens_for(_OrmSession, "after_begin")
    def _tell_postgres_who_is_asking(sess, transaction, connection):
        """Row-level security needs to know the current user. Set per transaction (so it resets by itself and is pooler-safe)."""
        mode, uid = "system", ""   # outside a request (start-up, scripts) the app acts as itself
        if has_request_context() and not _STARTUP.get():
            mode = "auth" if request.endpoint in ("login", "register") else "user"
            raw = session.get("uid")
            uid = str(raw) if isinstance(raw, int) else ""
        connection.exec_driver_sql("SELECT set_config('app.uid', %s, true), set_config('app.mode', %s, true)", (uid, mode))


DB_STATE = {"ready": False, "error": None}


def init_db():
    """Set up the database at start-up, and again on a request if it failed, so a database hiccup (e.g. Neon waking up, or a
    wrong DATABASE_URL) shows a friendly page and a readable log line instead of crashing the function."""
    if DB_STATE["ready"]: return True
    try:
        with app.app_context():
            init_database()
        DB_STATE.update(ready=True, error=None)
    except Exception as e:
        import traceback
        DB_STATE["error"] = type(e).__name__
        print("DATABASE START-UP FAILED:\n" + traceback.format_exc(), flush=True)   # shows up in Vercel > Logs
        try: db.session.remove()
        except Exception: pass
    return DB_STATE["ready"]


init_db()


def current_user():
    uid = session.get("uid")
    if not uid or not DB_STATE["ready"]: return None   # database down: render the error page without touching it
    try:
        return db.session.get(User, uid)
    except Exception:   # the database failed mid-request (password changed, Neon asleep): never let the error page itself crash
        try: db.session.rollback()
        except Exception: pass
        DB_STATE["ready"] = False   # the next request re-checks the connection and shows the friendly 503 page until it works
        return None


# ---------------------------------------------------------------- password policy (no length rule, just no weak or leaked passwords)
COMMON_PASSWORDS = set("""
123456 1234567 12345678 123456789 1234567890 12345 1234 111111 000000 121212 123123 112233 654321 666666 777777 888888 999999 987654321
123321 1q2w3e 1q2w3e4r 1qaz2wsx 123qwe 12345a 123abc abc123 abc1234 abcd1234 abcdef abcdefg qwerty qwerty1 qwerty123 qwertyuiop qwe123
asdfgh asdfghjk asdf1234 zxcvbn zxcvbnm password password1 password12 password123 passw0rd p@ssw0rd p@ssword pass1234 pass123 pass word
iloveyou iloveyou1 iloveu ilovemom ilovedad ilove you love lovely lover1 princess prince angel angel1 sunshine butterfly flower
superman batman spiderman pokemon naruto minecraft roblox fortnite football soccer barcelona chelsea arsenal liverpool manutd madrid
monkey dragon master hello hello123 welcome welcome1 admin admin123 administrator letmein login secret secret1 secret123 trustno1
shadow michael jordan tigger buster daniel jessica ashley nicole hunter freedom whatever computer internet starwars cookie cookie1
school school1 school123 student student1 pupil teacher teacher1 class class1 classroom learning learn study books bookworm
nigeria nigeria1 lagos abuja naija naija1 allah allah123 bismillah jesus jesus1 godisgood godislove blessed blessing
grade1 grade2 grade3 grade4 grade5 grade6 grade 60seconds sixtyseconds 60secondsoffame fame mathematics english science
temp1234 changeme change123 default test test123 testing guest user user123 qazwsx qazwsxedc zaq12wsx
aaaaaa aaaaaaaa aaa111 a1b2c3 a1b2c3d4 1a2b3c 1a2b3c4d 11111111 00000000 12341234 11223344 12121212 123456a 1234qwer
""".split())


def _pwned_count(pw):
    """How many times this password appears in known data breaches (Have I Been Pwned k-anonymity range API: only the first 5
    characters of the hash leave the server). Returns 0 if the service can't be reached, so sign-up never breaks because of it."""
    if os.environ.get("DISABLE_PWNED_CHECK") == "1": return 0
    sha = hashlib.sha1(pw.encode("utf-8")).hexdigest().upper()
    try:
        req = urllib.request.Request(f"https://api.pwnedpasswords.com/range/{sha[:5]}", headers={"Add-Padding": "true", "User-Agent": "60-seconds-of-fame"})
        with urllib.request.urlopen(req, timeout=2) as r: body = r.read().decode("utf-8", "ignore")
    except Exception:
        return 0
    for line in body.splitlines():
        h, _, c = line.partition(":")
        if h.strip() == sha[5:]: return int(c.strip() or 0)
    return 0


def password_problem(pw, *names):
    """Message to show when a new password is too weak (common, based on the username/email, repeated characters, or found in
    a data breach). None means it is fine."""
    low = pw.lower()
    base = low.rstrip("0123456789!@#$.?")   # "password99!" is as weak as "password"
    if low in COMMON_PASSWORDS or base in COMMON_PASSWORDS or len(set(low)) <= 2 or low in {f"grade{n}" for n in range(1, 6)}:
        return "That password is too easy to guess. Try something longer and more personal, like three words you will remember."
    for n in names:
        n = (n or "").lower().split("@")[0]
        if len(n) >= 3 and (low == n or base == n or n in low and len(low) - len(n) <= 3):
            return "Your password can't be your username or email. Choose something different."
    if _pwned_count(pw):
        return "That password has appeared in online data leaks, so it isn't safe. Please choose a different one."
    return None


# ---------------------------------------------------------------- CSRF protection
def csrf_token():
    """One random token per browser session, put in every form and sent as a header by the page scripts."""
    if "csrf" not in session: session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


@app.before_request
def make_csp_nonce():
    g.csp_nonce = secrets.token_urlsafe(16)


@app.after_request
def security_headers(resp):
    """Browser-side protections: no framing (clickjacking), no MIME sniffing, HTTPS only on Vercel, and a Content-Security-Policy
    that only runs scripts from this site (plus our own inline snippets, which carry a one-time nonce). That limits the damage
    of any future cross-site-scripting bug."""
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
    resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if os.environ.get("VERCEL"): resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if resp.mimetype == "text/html":
        nonce = g.get("csp_nonce", "")
        resp.headers["Content-Security-Policy"] = (
            f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'")
        resp.headers.setdefault("Cache-Control", "private, no-cache")   # logged-in pages are never kept by shared caches
    return resp


@app.before_request
def csrf_protect():
    """Every request that changes data must carry the session's token, so another website cannot make a signed-in
    teacher's or pupil's browser submit a form for them."""
    if request.method in ("GET", "HEAD", "OPTIONS") or not app.config.get("CSRF_ENABLED", True): return
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
        if request.path.startswith("/api/"): return jsonify(error="Your session expired. Refresh the page and try again."), 400
        abort(400)


# ---------------------------------------------------------------- sign-in lockout (per IP + username, stored in the database)
LOGIN_MAX, LOGIN_USER_MAX, LOGIN_WINDOW = 3, 10, timedelta(minutes=15)


def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()   # Vercel sets this to the real client address
    return (fwd or request.remote_addr or "?")[:64]


def login_locked_minutes(ident, ip):
    """Minutes left on a lockout (0 = allowed): 3 failures in 15 minutes for this IP + username, or 10 for the username from anywhere."""
    since = datetime.utcnow() - LOGIN_WINDOW
    left = 0
    for q, limit in ((LoginFailure.query.filter_by(username=ident, ip=ip), LOGIN_MAX), (LoginFailure.query.filter_by(username=ident), LOGIN_USER_MAX)):
        rows = [r.created_at for r in q.filter(LoginFailure.created_at >= since).order_by(LoginFailure.created_at)]
        if len(rows) >= limit:
            secs = (rows[len(rows) - limit] + LOGIN_WINDOW - datetime.utcnow()).total_seconds()
            left = max(left, int(-(-secs // 60)) or 1)
    return left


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


def active_pupil():
    """SQL filter: pupils who have not left the school (older rows have no value, which counts as active)."""
    return or_(User.archived.is_(None), User.archived == False)  # noqa: E712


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


def achievements(attempts, week, streak=0):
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
    for subj, title in (("math", "Mathematics Star"), ("english", "English Champion"), ("science", "Science Explorer"), ("mult", "Tables Star")):
        add(subj + "_star", title, ICONS[subj], f"Score {STAR_TARGET[subj]} or more correct in a {LABELS[subj]} test.",
            best(subj) >= STAR_TARGET[subj], f"Best {LABELS[subj]} score: {best(subj)} of {STAR_TARGET[subj]}")
    add("consistency", "Consistency Award", "calendar", "Take a test on 3 different days within 7 days.",
        days >= 3, f"Active on {days} of the last 7 days (3 needed)")
    add("streak", "Streak Keeper", "bolt", f"Practise or play on {STREAK_TARGET} days in a row.",
        streak >= STREAK_TARGET, f"Current streak: {streak} day{'s' if streak != 1 else ''} ({STREAK_TARGET} needed)")
    add("pb", "Personal Best", "trend", "Beat your own best score in a subject.",
        any(getattr(a, "is_pb", False) for a in atts), "Beat a previous best score to unlock")
    add("accuracy", "Accuracy Milestone", "check", "Reach 80% accuracy across at least 50 answers.",
        answered >= 50 and acc_all >= 80, f"{acc_all}% accuracy over {answered} of 50 answers" if answered else "No answers recorded yet")
    return out


def board_rows(subject, me, start=None, end=None, class_id=None):
    """Best score per student for one subject (same rules as before; optional date window)."""
    qy = (db.session.query(User.id, User.username, func.max(Attempt.score), func.count(Attempt.id), User.avatar)
          .join(Attempt).filter(Attempt.subject == subject, User.is_super == False, active_pupil()))
    qy = qy.filter(User.grade == me.grade)   # same grade only: every grade now answers its own level of question
    if class_id: qy = qy.filter(User.class_id == class_id)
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


# ---------------------------------------------------------------- learning helpers (weak topics, streaks, encouragement)
def topic_stats_many(uids):
    """{uid: [topic rows]} with accuracy per topic (subject + category) from timed tests AND practice answers, in 2 queries
    for any number of pupils. Multiplication is shown by table elsewhere."""
    t = defaultdict(lambda: [0, 0])
    ok_ = lambda col: func.sum(case((col, 1), else_=0))
    if not uids: return {}
    for uid, subj, cat, n, ok in (db.session.query(Attempt.user_id, Question.subject, Question.category, func.count(), ok_(AttemptAnswer.is_correct))
                                  .select_from(AttemptAnswer).join(Attempt, AttemptAnswer.attempt_id == Attempt.id)
                                  .join(Question, AttemptAnswer.question_id == Question.id)
                                  .filter(Attempt.user_id.in_(uids), Question.subject != "mult")
                                  .group_by(Attempt.user_id, Question.subject, Question.category)).all() + \
                                 (db.session.query(PracticeAnswer.user_id, Question.subject, Question.category, func.count(), ok_(PracticeAnswer.is_correct))
                                  .select_from(PracticeAnswer).join(Question, PracticeAnswer.question_id == Question.id)
                                  .filter(PracticeAnswer.user_id.in_(uids), Question.subject != "mult")
                                  .group_by(PracticeAnswer.user_id, Question.subject, Question.category)).all():
        t[(uid, subj, cat)][0] += n; t[(uid, subj, cat)][1] += int(ok or 0)
    out = defaultdict(list)
    for (uid, subj, cat), (n, ok) in t.items(): out[uid].append(dict(subject=subj, category=cat, n=n, acc=round(100 * ok / n)))
    return out


def topic_stats(uid):
    return topic_stats_many([uid]).get(uid, [])


def _weakest(rows, subject=None, limit=5):
    rows = [r for r in rows if r["n"] >= WEAK_MIN and r["acc"] < WEAK_BELOW and (not subject or r["subject"] == subject)]
    return sorted(rows, key=lambda r: (r["acc"], -r["n"], r["subject"], r["category"]))[:limit]


def weak_topics(uid, subject=None, limit=5):
    return _weakest(topic_stats(uid), subject, limit)


def streak_info(uid):
    """Consecutive UTC days with at least one test, practice answer or question of the day. Today not yet played keeps yesterday's streak alive."""
    days = {d[0].date() for d in db.session.query(Attempt.created_at).filter(Attempt.user_id == uid)}
    days |= {d[0].date() for d in db.session.query(PracticeAnswer.created_at).filter(PracticeAnswer.user_id == uid)}
    today = datetime.utcnow().date()
    day = today if today in days else today - timedelta(days=1)
    cur = 0
    while day in days:
        cur += 1; day -= timedelta(days=1)
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best, prev = max(best, run), d
    return dict(current=cur, best=best, today=today in days)


def encourage(accuracy, attempted, is_pb=False, first=False):
    """Short encouraging line for the result screen. Text only, no sounds."""
    if not attempted: return "No worries. Take a breath and try again, you can do this."
    if is_pb: return "A new personal best! Your practice is paying off."
    if first: return "Great start! Every test makes the next one easier."
    if accuracy >= 90: return "Outstanding work! You really know this."
    if accuracy >= 75: return "Well done! You are doing really well."
    if accuracy >= 50: return "Good effort! A little more practice and you will climb higher."
    return "Keep going! Mistakes are how we learn. Try Practice mode to build confidence."


def question_of_the_day(me):
    """Same question for every pupil of a grade on a given UTC day (picked from the grade's visible questions)."""
    qs = (Question.query.filter(Question.grade == me.grade, Question.subject.in_(BANK_SUBJECTS), live())
          .order_by(Question.id).all())
    if not qs: return None
    return random.Random(f"qotd-{datetime.utcnow().date()}-{me.grade}").choice(qs)


def pick_questions(me, subject, limit=150, mode="timed"):
    """Questions for one test, adaptive: unseen first, weak topics first, and a difficulty that follows the pupil.
    Difficulty of a question = how often pupils got it right (needs 5+ answers; unknown counts as medium)."""
    q = Question.query.filter(Question.subject == subject, live())
    if subject in BANK_SUBJECTS: q = q.filter(Question.grade == me.grade)   # each grade gets its own level of question
    if subject == "mult": q = q.filter(Question.category.in_([str(t) for t in GRADE_TABLES[me.grade]]))
    qs = q.all()
    if not qs: return []
    ids = [x.id for x in qs]
    seen = {r[0] for r in db.session.query(AttemptAnswer.question_id).join(Attempt).filter(Attempt.user_id == me.id)}
    seen |= {r[0] for r in db.session.query(PracticeAnswer.question_id).filter(PracticeAnswer.user_id == me.id)}
    rate = {}
    for qid, n, ok in (db.session.query(AttemptAnswer.question_id, func.count(), func.sum(case((AttemptAnswer.is_correct, 1), else_=0)))
                       .filter(AttemptAnswer.question_id.in_(ids)).group_by(AttemptAnswer.question_id)):
        if n >= 5: rate[qid] = (ok or 0) / n
    recent = (Attempt.query.filter_by(user_id=me.id, subject=subject).order_by(Attempt.id.desc()).limit(3).all())
    answered = sum(a.attempted for a in recent)
    acc = sum(a.score for a in recent) / answered if answered else None
    target = 0.7 if acc is None else 0.9 if acc < 0.5 else 0.7 if acc < 0.8 else 0.5   # struggling: easier, flying: harder
    weak = {r["category"] for r in weak_topics(me.id, subject, limit=10)}
    key = {x.id: (x.id in seen, x.category not in weak, abs(rate.get(x.id, 0.7) - target) + random.random() * 0.3) for x in qs}
    qs.sort(key=lambda x: key[x.id])
    return qs[:limit]


# School-wide XP ranking. XP = tests (10 per correct answer + 5 per test) + practice (3 per correct) + question of the day (10).
# Row-level security hides other grades from a pupil, so with RLS on this runs inside a SECURITY DEFINER function that returns
# only pupil id, username, avatar, grade, class and total XP (never answers or scores per test).
XP_RANK_SQL = f"""SELECT u.id AS uid, u.username AS name, u.avatar AS avatar, u.grade AS grade, u.class_id AS class_id, c.name AS class_name,
  (COALESCE((SELECT SUM(a.score * {XP_PER_CORRECT} + {XP_PER_TEST}) FROM attempt a WHERE a.user_id = u.id), 0)
 + COALESCE((SELECT SUM(CASE WHEN p.kind = 'qotd' THEN 10 ELSE 3 END) FROM practice_answer p WHERE p.user_id = u.id AND p.is_correct), 0)) AS xp
FROM "user" u LEFT JOIN classroom c ON c.id = u.class_id
WHERE NOT COALESCE(u.is_super, false) AND NOT COALESCE(u.archived, false)"""
XP_FUNCTION_SQL = ("CREATE OR REPLACE FUNCTION app_xp_rank() RETURNS TABLE(uid int, name text, avatar text, grade int, class_id int, class_name text, xp bigint) "
                   "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $f$ " + XP_RANK_SQL + " $f$")


def xp_board():
    """Every active pupil in the school with total XP, highest first (ties by name)."""
    sql = "SELECT * FROM app_xp_rank()" if RLS_ON else XP_RANK_SQL
    rows = [dict(r._mapping) for r in db.session.execute(text(sql))]
    for r in rows: r["xp"] = int(r["xp"] or 0)
    rows.sort(key=lambda r: (-r["xp"], r["name"].lower()))
    prev, rank = None, 0
    for i, r in enumerate(rows, 1):
        if r["xp"] != prev: rank, prev = i, r["xp"]
        r["rank"] = rank; r["level"] = level_info(r["xp"])["name"]
    return rows


@app.route("/ranking")
@login_required
def ranking():
    me = current_user()
    allrows = xp_board()
    scope = request.args.get("scope", "class" if me.class_id and not me.is_super else "grade")
    if scope not in ("class", "grade", "school", "classes"): scope = "grade"
    cid = me.class_id
    if me.is_super:
        try: cid = int(request.args.get("class_id")) if request.args.get("class_id") else None
        except ValueError: cid = None
    my_classes = Classroom.query.filter_by(grade=me.grade).order_by(Classroom.name).all() if me.is_super else []
    if scope == "class" and not cid: scope = "grade"
    if scope == "class": rows = [r for r in allrows if r["class_id"] == cid]
    elif scope == "grade": rows = [r for r in allrows if r["grade"] == me.grade]
    else: rows = allrows
    if scope in ("class", "grade"):   # ranks inside the group, not the school
        prev, rank = None, 0
        rows = [dict(r) for r in rows]
        for i, r in enumerate(rows, 1):
            if r["xp"] != prev: rank, prev = i, r["xp"]
            r["rank"] = rank
    class_rows = []
    if scope == "classes":
        groups = {}
        for r in allrows:
            if r["class_id"]: groups.setdefault((r["class_id"], r["class_name"], r["grade"]), []).append(r["xp"])
        class_rows = sorted([dict(id=k[0], name=k[1], grade=k[2], pupils=len(v), total=sum(v), avg=round(sum(v) / len(v)))
                             for k, v in groups.items()], key=lambda x: (-x["avg"], x["name"]))
        prev, rank = None, 0
        for i, r in enumerate(class_rows, 1):
            if r["avg"] != prev: rank, prev = i, r["avg"]
            r["rank"] = rank
    mine_all = next((r for r in allrows if r["uid"] == me.id), None)
    top = rows[:50]
    mine = next((r for r in rows if r["uid"] == me.id), None)
    cname = next((r["class_name"] for r in allrows if r["class_id"] == cid), None) if cid else None
    return render_template("ranking.html", scope=scope, rows=top, total=len(rows), mine=mine if mine and mine not in top else None,
                           mine_school=mine_all, school_total=len(allrows), class_rows=class_rows, my_classes=my_classes, cid=cid,
                           class_name=cname, has_class=bool(cid))


def xp_extra(uid):
    """XP from practice (3 per correct answer) and the question of the day (10), on top of tests (see xp_of)."""
    prac = dict(db.session.query(PracticeAnswer.kind, func.count()).filter(PracticeAnswer.user_id == uid,
                PracticeAnswer.is_correct == True).group_by(PracticeAnswer.kind).all())  # noqa: E712
    return 3 * prac.get("practice", 0) + 10 * prac.get("qotd", 0)


def xp_info(uid):
    """XP and level, computed from saved answers so it can never drift."""
    return level_info(xp_of(Attempt.query.filter_by(user_id=uid).all()) + xp_extra(uid))


def week_start():
    today = datetime.utcnow().date()
    return datetime.combine(today - timedelta(days=today.weekday()), datetime.min.time())


def goal_progress(grade):
    """(done, target) for the grade's weekly goal, or None when the teacher hasn't set one."""
    g = db.session.get(WeeklyGoal, grade)
    if not g: return None
    start = week_start()
    pupils = db.session.query(User.id).filter(User.grade == grade, User.is_super == False, active_pupil())
    timed = (db.session.query(func.coalesce(func.sum(Attempt.score), 0))
             .filter(Attempt.user_id.in_(pupils), Attempt.created_at >= start).scalar() or 0)
    prac = (db.session.query(func.count(PracticeAnswer.id))
            .filter(PracticeAnswer.user_id.in_(pupils), PracticeAnswer.created_at >= start, PracticeAnswer.is_correct == True).scalar() or 0)  # noqa: E712
    done = int(timed) + prac
    return dict(done=done, target=g.target, pct=min(100, round(100 * done / g.target)), reached=done >= g.target)


def assignments_for(u, include_old=False):
    """Homework visible to a pupil (their grade, and their class if the task is for one class)."""
    qy = Assignment.query.filter(Assignment.grade == u.grade, or_(Assignment.class_id.is_(None), Assignment.class_id == u.class_id))
    if not include_old: qy = qy.filter(Assignment.due >= date.today() - timedelta(days=7))
    return qy.order_by(Assignment.due, Assignment.id).all()


def done_users(a, uids):
    """Pupils (from uids) who finished assignment a: a timed test in its subject, taken after it was set, with a high enough score."""
    if not uids: return set()
    return {r[0] for r in db.session.query(Attempt.user_id).filter(
        Attempt.user_id.in_(uids), Attempt.subject == a.subject, Attempt.created_at >= a.created_at,
        Attempt.score >= (a.min_score or 0)).distinct()}


def homework_view(u):
    out = []
    for a in assignments_for(u):
        done = u.id in done_users(a, [u.id])
        days = (a.due - date.today()).days
        out.append(dict(a=a, done=done, days=days, state="done" if done else "overdue" if days < 0 else "due"))
    return out


def recent_notices(grade):
    return (Announcement.query.filter(Announcement.grade == grade, Announcement.created_at >= datetime.utcnow() - timedelta(days=14))
            .order_by(Announcement.created_at.desc()).limit(3).all())


def spark_points(values, w=300, h=72, pad=6):
    top = max(max(values), 1) if values else 1
    n = len(values)
    return [(round(pad + (w - 2 * pad) * (i / (n - 1) if n > 1 else .5), 1),
             round(h - pad - (h - 2 * pad) * v / top, 1)) for i, v in enumerate(values)]


def heat_band(acc, n=1):
    if not n: return "none"
    return "h4" if acc >= 85 else "h3" if acc >= 70 else "h2" if acc >= 50 else "h1"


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
    return dict(csrf_token=csrf_token, csp_nonce=lambda: g.get("csp_nonce", ""), user=current_user(), SUBJECTS=SUBJECTS, ICONS=ICONS, LABELS=LABELS, AVATARS=AVATARS)


PLAY_ENDPOINTS = {"quiz", "practice", "api_questions", "api_quiz_begin", "api_submit", "api_practice_check", "api_qotd"}


@app.before_request
def ensure_db():
    if request.path == "/healthz" or init_db(): return None
    if request.path.startswith("/api/"): return jsonify(error="The database is not reachable yet. Try again."), 503
    return _error(503, "We can't reach the database", "This is usually brief. Please reload in a few seconds.")


@app.route("/healthz")
def healthz():
    """Safe status page for a failed deploy (no secrets: only yes/no flags and package versions)."""
    import sys
    from importlib.metadata import version, PackageNotFoundError
    def v(n):
        try: return version(n)
        except PackageNotFoundError: return "missing"
    return jsonify(database_ready=DB_STATE["ready"], database_error=DB_STATE["error"],
                   uses_postgres=DB_URI.startswith("postgresql"), rls_on=RLS_ON, has_admin_url=bool(ADMIN_URI),
                   has_DATABASE_URL=bool(os.environ.get("DATABASE_URL")), has_POSTGRES_URL=bool(os.environ.get("POSTGRES_URL")),
                   has_SECRET_KEY=bool(os.environ.get("SECRET_KEY")), on_vercel=bool(os.environ.get("VERCEL")),
                   python=sys.version.split()[0],
                   packages={n: v(n) for n in ("Flask", "Flask-SQLAlchemy", "SQLAlchemy", "psycopg", "psycopg-binary", "reportlab", "Werkzeug")})


@app.before_request
def block_play_for_archived():
    """Pupils who have left (archived) can still sign in and see their own data, but cannot take tests or answer questions."""
    if request.endpoint not in PLAY_ENDPOINTS: return
    uid = session.get("uid")
    u = db.session.get(User, uid) if uid else None
    if u and u.archived:
        if request.path.startswith("/api/"): return jsonify(error="This account is archived. You can view your results but not play."), 403
        flash("Your account is archived. You can still view your results, but tests and practice are closed.")
        return redirect(url_for("dashboard"))


@app.before_request
def force_password_change():
    """A pupil given a temporary password must choose their own before using anything else."""
    if request.endpoint in (None, "static", "logout", "profile", "favicon", "sw", "manifest", "offline"): return
    uid = session.get("uid")
    u = db.session.get(User, uid) if uid else None
    if u and u.must_change_password:
        if request.path.startswith("/api/"): return jsonify(error="change your password first"), 403
        flash("Please choose a new password to continue.")
        return redirect(url_for("profile"))


@app.route("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="favicon.svg"), code=301)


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
        elif password_problem(p, u, e):
            flash(password_problem(p, u, e))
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
        ip = client_ip(); key = ident[:80]
        wait = login_locked_minutes(key, ip)
        if wait:
            flash(f"Too many failed sign-ins. Please wait {wait} minute{'s' if wait != 1 else ''} and try again.")
            return render_template("login.html"), 429
        usr = User.query.filter((func.lower(User.username) == ident) | (User.email == ident)).first()
        if usr and check_password_hash(usr.password_hash, request.form.get("password", "")):
            LoginFailure.query.filter_by(username=key, ip=ip).delete()
            if app.config.get("FORCE_TEACHER_PASSWORD_CHANGE", True) and usr.is_super and request.form.get("password", "") == f"grade{usr.grade}":   # the public starting password: make them choose their own now
                usr.must_change_password = True
            usr.last_login = datetime.utcnow(); db.session.commit()
            session.clear(); session["uid"] = usr.id
            nxt = request.args.get("next", "")
            if nxt.startswith("/") and not nxt.startswith("//") and not (usr.is_super and nxt.startswith("/dashboard")):
                return redirect(nxt)
            return redirect(home_for(usr))
        db.session.add(LoginFailure(username=key, ip=ip))
        LoginFailure.query.filter(LoginFailure.created_at < datetime.utcnow() - timedelta(days=1)).delete()   # keep the table small
        db.session.commit()
        wait = login_locked_minutes(key, ip)
        if wait: flash(f"Too many failed sign-ins. Please wait {wait} minute{'s' if wait != 1 else ''} and try again.")
        else:
            left = LOGIN_MAX - LoginFailure.query.filter_by(username=key, ip=ip).filter(LoginFailure.created_at >= datetime.utcnow() - LOGIN_WINDOW).count()
            flash(f"Invalid username or password. {left} {'try' if left == 1 else 'tries'} left before a short lockout.")
        return render_template("login.html"), (429 if wait else 200)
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
    streak = streak_info(u.id)
    qotd = question_of_the_day(u)
    qotd_done = bool(qotd and PracticeAnswer.query.filter_by(user_id=u.id, kind="qotd", question_id=qotd.id)
                     .filter(PracticeAnswer.created_at >= datetime.combine(datetime.utcnow().date(), datetime.min.time())).first())
    return render_template("dashboard.html", level=xp_info(u.id), notices=recent_notices(u.grade), homework=homework_view(u),
                           goal=goal_progress(u.grade), streak=streak, weak=weak_topics(u.id), qotd=qotd, qotd_done=qotd_done,
                           attempts=attempts[:8], stats=stats, tables=GRADE_TABLES[u.grade],
                           week=week, week_total=sum(d["n"] for d in week), week_days=sum(1 for d in week if d["n"]),
                           total=len(attempts), accuracy=round(100 * correct / answered) if answered else None,
                           standing=standing, achievements=achievements(attempts, week, streak['current']),
                           daily=goal_info(attempts))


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
    """Adaptive question list (see pick_questions). Correct answers are NOT sent."""
    if subject not in SUBJECTS: abort(404)
    me = current_user()
    if me.is_super: return jsonify(error="superusers cannot take tests"), 403
    practice = request.args.get("mode") == "practice"
    qs = pick_questions(me, subject, limit=PRACTICE_ROUND if practice else 150)
    out = []
    for q in qs:
        o = json.loads(q.options); random.shuffle(o)
        out.append(dict(id=q.id, text=q.text, options=o, category=q.category))
    if not practice:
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
    mine_ = att.user_id == me.id
    ms = [r.time_ms for r in att.answers if r.time_ms]
    mine, is_pb = att.user_id == me.id, prev_best is not None and att.score > prev_best
    extra = {}
    if mine:
        upto = [a for a in Attempt.query.filter_by(user_id=me.id).all() if a.id <= att.id]
        other = xp_extra(me.id)
        lv0, lv1 = level_info(xp_of([a for a in upto if a.id < att.id]) + other), level_info(xp_of(upto) + other)
        fresh = (datetime.utcnow() - att.created_at).total_seconds() < 180   # just finished: celebrate once, not on later visits
        perfect = att.attempted >= PERFECT_MIN and att.score == att.attempted
        extra = dict(fresh=fresh, level=lv1, level_up=lv1["level"] > lv0["level"], perfect=perfect,
                     xp_gain=att.score * XP_PER_CORRECT + XP_PER_TEST, goal=goal_info(upto, att.created_at.date()),
                     celebrate=fresh and att.score > 0 and (is_pb or perfect or not prev or lv1["level"] > lv0["level"]))
    return render_template("result.html", att=att, mine=mine, first=not prev, prev_best=prev_best, is_pb=is_pb,
                           avg_sec=round(sum(ms) / len(ms) / 1000, 1) if ms else None,
                           subj_avg=round(sum(a.score for a in same) / len(same), 1), n_wrong=att.attempted - att.score,
                           cheer=encourage(att.accuracy, att.attempted, prev_best is not None and att.score > prev_best, not prev),
                           weak=weak_topics(att.user_id, att.subject, 3) if mine_ else [], **extra)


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
    scope = request.args.get("scope", "grade")
    class_id = me.class_id if scope == "class" and me.class_id and not me.is_super else None
    if scope == "class" and not class_id: scope = "grade"
    rows = rank_rows(board_rows(subject, me, start=start, class_id=class_id))
    movement = False
    if period == "all":   # rank movement = rank now vs. rank using only attempts older than 7 days
        before = rank_rows(board_rows(subject, me, end=now - timedelta(days=7), class_id=class_id))
        if before:
            movement, old = True, {r["uid"]: r["rank"] for r in before}
            for r in rows: r["move"] = (old[r["uid"]] - r["rank"]) if r["uid"] in old else None
    mine = next((r for r in rows if r["uid"] == me.id and not me.is_super), None)
    top = rows[:10]
    return render_template("leaderboard.html", subject=subject, period=period, rows=top, total=len(rows),
                           mine=mine if mine and mine not in top else None, movement=movement, scope=scope,
                           my_class=db.session.get(Classroom, me.class_id) if me.class_id else None)


@app.route("/export.csv")
@login_required
def export():
    rows = (AttemptAnswer.query.join(Attempt).filter(Attempt.user_id == session["uid"])
            .options(joinedload(AttemptAnswer.attempt), joinedload(AttemptAnswer.question)).order_by(Attempt.created_at).all())
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["attempt_id", "date_utc", "subject", "question", "your_answer", "correct_answer", "correct", "time_ms"])
    for r in rows:
        w.writerow([r.attempt_id, r.attempt.created_at.isoformat(), r.attempt.subject, r.question.text,
                    r.chosen, r.question.answer, int(r.is_correct), r.time_ms])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=my_60_seconds_data.csv"})


# ---------------------------------------------------------------- teacher reports
def class_students(me):
    return User.query.filter_by(grade=me.grade, is_super=False).filter(active_pupil()).order_by(User.username).all()


def student_stats_many(users, since=None):
    """Report numbers for many pupils with a fixed handful of queries (the old per-pupil version ran about 20 queries each,
    so a class of 40 took 780 queries and timed out on Vercel + Neon). Same output shape as student_stats()."""
    if not users: return []
    uids = [u.id for u in users]
    cond = [Attempt.user_id.in_(uids)] + ([Attempt.created_at >= since] if since else [])
    by_user = defaultdict(list)
    for a in Attempt.query.filter(*cond).order_by(Attempt.created_at, Attempt.id): by_user[a.user_id].append(a)
    ms = {r[0]: (r[1] or 0, r[2]) for r in (db.session.query(AttemptAnswer.attempt_id, func.sum(AttemptAnswer.time_ms), func.count())
                                           .join(Attempt, AttemptAnswer.attempt_id == Attempt.id)
                                           .filter(*cond, AttemptAnswer.time_ms > 0).group_by(AttemptAnswer.attempt_id))}
    tables = defaultdict(dict)
    for uid, cat, n, ok in (db.session.query(Attempt.user_id, Question.category, func.count(), func.sum(case((AttemptAnswer.is_correct, 1), else_=0)))
                            .select_from(AttemptAnswer).join(Attempt, AttemptAnswer.attempt_id == Attempt.id)
                            .join(Question, AttemptAnswer.question_id == Question.id)
                            .filter(*cond, Attempt.subject == "mult").group_by(Attempt.user_id, Question.category)):
        tables[uid][int(cat)] = dict(n=n, acc=round(100 * (ok or 0) / n))
    topics = topic_stats_many(uids)
    last_ever = dict(db.session.query(Attempt.user_id, func.max(Attempt.created_at)).filter(Attempt.user_id.in_(uids)).group_by(Attempt.user_id).all())
    now_ = datetime.utcnow()   # inactivity ignores the date-range filter: it always looks at the latest test ever
    out = []
    for u in users:
        atts = by_user.get(u.id, [])
        st = dict(user=u, attempts=len(atts), last=atts[-1].created_at if atts else None, subjects={})
        last_any = last_ever.get(u.id)
        idle = (now_ - (last_any or u.created_at or now_)).days   # never played: counts from sign-up
        st.update(last_any=last_any, never=last_any is None, idle_days=idle, inactive=idle >= INACTIVE_DAYS)
        for s_ in SUBJECTS:
            a = [x for x in atts if x.subject == s_]
            tot, ok = sum(x.attempted for x in a), sum(x.score for x in a)
            msum = sum(ms[x.id][0] for x in a if x.id in ms); mcnt = sum(ms[x.id][1] for x in a if x.id in ms)
            st["subjects"][s_] = dict(count=len(a), total=ok, best=max((x.score for x in a), default=0),
                avg=round(ok / len(a), 1) if a else 0, acc=round(100 * ok / tot) if tot else 0, answered=tot,
                avg_sec=round(msum / mcnt / 1000, 1) if mcnt else 0,
                minutes=round(sum(x.duration_s or 0 for x in a) / 60, 1), trend=[x.score for x in a[-5:]])
        st["tables"] = dict(sorted(tables[u.id].items()))
        weak = sorted((v["acc"], k) for k, v in st["tables"].items() if v["n"] >= 3 and v["acc"] < 80)[:3]
        st["weak"] = [k for _, k in weak]
        st["weak_topics"] = _weakest(topics.get(u.id, []), limit=4)
        out.append(st)
    return out


def student_stats(u, since=None):
    return student_stats_many([u], since)[0]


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
    rows = student_stats_many(class_students(me), since)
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
    atts = annotate_attempts(Attempt.query.filter_by(user_id=u.id).options(selectinload(Attempt.answers).joinedload(AttemptAnswer.question))
                             .order_by(Attempt.created_at.desc()).all())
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
    for st in student_stats_many(class_students(me)):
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
    pupils = class_students(me)
    mine = defaultdict(list)
    for a in Attempt.query.filter(Attempt.user_id.in_([p.id for p in pupils] or [0])).order_by(Attempt.created_at): mine[a.user_id].append(a)
    for u in pupils:
        for a in mine[u.id]:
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
    buf = build_pdf(me, student_stats_many(class_students(me)))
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
        elif u.must_change_password and check_password_hash(u.password_hash, new):
            flash("Choose a new password that is different from the temporary one.")
        elif password_problem(new, u.username, u.email): flash(password_problem(new, u.username, u.email))
        else:
            u.password_hash = generate_password_hash(new); u.must_change_password = False; db.session.commit()
            flash("Password updated.", "success")
            return redirect(url_for("profile"))
    atts = Attempt.query.filter_by(user_id=u.id).all()
    answered, correct = sum(a.attempted for a in atts), sum(a.score for a in atts)
    return render_template("profile.html", my_class=db.session.get(Classroom, u.class_id) if u.class_id else None, total=len(atts), accuracy=round(100 * correct / answered) if answered else None,
                           level=None if u.is_super else xp_info(u.id))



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
    top = hits[:8]
    counts = dict(db.session.query(Attempt.user_id, func.count()).filter(Attempt.user_id.in_([u.id for u in top] or [0])).group_by(Attempt.user_id))
    return jsonify(total=len(hits), results=[dict(id=u.id, username=u.username, email=u.email, attempts=counts.get(u.id, 0)) for u in top])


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
    PracticeAnswer.query.filter_by(user_id=uid).delete()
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
    audit("pupil_results_cleared", f"{u.username}: {n} tests")
    db.session.commit()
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
    audit("pupil_removed", f"{name} (Grade {u.grade})")
    db.session.delete(u); db.session.commit()
    flash(f"Account {name} was removed.", "success")
    return redirect(url_for("report") + "#students")


# ---------------------------------------------------------------- practice mode and question of the day
@app.route("/practice/<subject>")
@login_required
def practice(subject):
    if subject not in SUBJECTS: abort(404)
    if current_user().is_super: return redirect(url_for("report"))
    return render_template("practice.html", subject=subject, round=PRACTICE_ROUND)


def _check_answer(me, qid, choice, kind):
    """Shared by practice and question of the day: only questions this pupil could be served, answer saved unranked."""
    q = db.session.get(Question, qid) if isinstance(qid, int) else None
    if not q or (q.subject in BANK_SUBJECTS and q.grade != me.grade): abort(404)
    if q.subject == "mult" and q.category not in [str(t) for t in GRADE_TABLES[me.grade]]: abort(404)
    choice = str(choice or "")[:100]
    ok = choice == q.answer
    db.session.add(PracticeAnswer(user_id=me.id, question_id=q.id, kind=kind, chosen=choice, is_correct=ok))
    db.session.commit()
    return dict(correct=ok, answer=q.answer, category=q.category)


@app.route("/api/practice/check", methods=["POST"])
@login_required
def api_practice_check():
    me = current_user()
    if me.is_super: return jsonify(error="superusers cannot practise"), 403
    d = request.get_json(silent=True) or {}
    return jsonify(_check_answer(me, d.get("id"), d.get("choice"), "practice"))


@app.route("/api/qotd", methods=["GET", "POST"])
@login_required
def api_qotd():
    me = current_user()
    if me.is_super: return jsonify(error="superusers cannot answer"), 403
    q = question_of_the_day(me)
    if not q: return jsonify(error="no question today"), 404
    start = datetime.combine(datetime.utcnow().date(), datetime.min.time())
    done = PracticeAnswer.query.filter_by(user_id=me.id, kind="qotd", question_id=q.id).filter(PracticeAnswer.created_at >= start).first()
    if request.method == "POST":
        if done: return jsonify(correct=done.is_correct, answer=q.answer, already=True)
        d = request.get_json(silent=True) or {}
        if d.get("id") != q.id: return jsonify(error="wrong question"), 400
        return jsonify(_check_answer(me, q.id, d.get("choice"), "qotd"))
    o = json.loads(q.options); random.shuffle(o)
    return jsonify(id=q.id, text=q.text, options=o, subject=LABELS[q.subject],
                   done=bool(done), correct=done.is_correct if done else None, answer=q.answer if done else None)


# ---------------------------------------------------------------- class groups
def _new_code():
    while True:
        code = "".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
        if not Classroom.query.filter_by(code=code).first(): return code


@app.route("/classes", methods=["GET", "POST"])
@super_required
def classes():
    me = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:40]
        if not name: flash("Give the class a name.")
        else:
            db.session.add(Classroom(name=name, code=_new_code(), grade=me.grade, teacher_id=me.id)); db.session.commit()
            flash(f"Class “{name}” created. Share its code with your pupils.", "success")
        return redirect(url_for("classes"))
    cls = Classroom.query.filter_by(grade=me.grade).order_by(Classroom.name).all()
    members = {c.id: User.query.filter_by(class_id=c.id).order_by(User.username).all() for c in cls}
    unassigned = User.query.filter_by(grade=me.grade, is_super=False, class_id=None).count()
    return render_template("classes.html", classes=cls, members=members, unassigned=unassigned, grade=me.grade)


def _class_for(me, cid):
    c = db.session.get(Classroom, cid)
    if not c or c.grade != me.grade: abort(404)
    return c


@app.route("/classes/<int:cid>/delete", methods=["POST"])
@super_required
def class_delete(cid):
    c = _class_for(current_user(), cid)
    User.query.filter_by(class_id=c.id).update({"class_id": None})
    audit("class_deleted", c.name)
    db.session.delete(c); db.session.commit()
    flash(f"Class “{c.name}” deleted. Its pupils stay in the grade.", "success")
    return redirect(url_for("classes"))


@app.route("/classes/<int:cid>/remove/<int:uid>", methods=["POST"])
@super_required
def class_remove(cid, uid):
    c = _class_for(current_user(), cid)
    u = db.session.get(User, uid)
    if u and u.class_id == c.id: u.class_id = None; db.session.commit()
    return redirect(url_for("classes"))


@app.route("/profile/join-class", methods=["POST"])
@login_required
def join_class():
    me = current_user()
    if me.is_super: abort(403)
    c = Classroom.query.filter_by(code=request.form.get("code", "").strip().upper()).first()
    if not c or c.grade != me.grade: flash("That class code wasn't found for your grade.")
    else:
        me.class_id = c.id; db.session.commit(); flash(f"You joined {c.name}.", "success")
    return redirect(url_for("profile"))


@app.route("/profile/leave-class", methods=["POST"])
@login_required
def leave_class():
    me = current_user()
    me.class_id = None; db.session.commit()
    flash("You left your class.", "success")
    return redirect(url_for("profile"))


# ---------------------------------------------------------------- question admin (teachers, no redeploy needed)
ADMIN_PAGE = 40


def _question_form(q=None):
    """Read and validate the question form. Returns (data, error)."""
    f = request.form
    d = dict(subject=f.get("subject", ""), category=f.get("category", "").strip()[:30], text=f.get("text", "").strip(),
             answer=f.get("answer", "").strip(), wrong=[w.strip() for w in (f.get("wrong1", ""), f.get("wrong2", ""), f.get("wrong3", "")) if w.strip()])
    if d["subject"] not in BANK_SUBJECTS: return d, "Choose a subject."
    if not d["category"]: return d, "Add a topic, for example “plants”."
    if not d["text"] or len(d["text"]) > 300: return d, "The question must be 1 to 300 characters."
    if not d["answer"] or len(d["answer"]) > 100 or any(len(w) > 100 for w in d["wrong"]): return d, "Answers must be 1 to 100 characters."
    if len(d["wrong"]) < 2: return d, "Add at least two wrong options."
    if len({d["answer"], *d["wrong"]}) != len(d["wrong"]) + 1: return d, "Every option must be different."
    return d, None


@app.route("/admin/questions")
@super_required
def admin_questions():
    me = current_user()
    subject = request.args.get("subject", "")
    status = request.args.get("status", "")
    term = request.args.get("q", "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    qy = Question.query.filter(Question.grade == me.grade, Question.subject.in_(BANK_SUBJECTS))
    if subject in BANK_SUBJECTS: qy = qy.filter(Question.subject == subject)
    if status == "hidden": qy = qy.filter(Question.active == False)  # noqa: E712
    if term: qy = qy.filter(Question.text.ilike(f"%{term}%"))
    total = qy.count()
    rows = qy.order_by(Question.subject, Question.category, Question.id).offset((page - 1) * ADMIN_PAGE).limit(ADMIN_PAGE).all()
    return render_template("admin_questions.html", rows=rows, total=total, page=page, pages=max(1, -(-total // ADMIN_PAGE)),
                           subject=subject, status=status, term=term, grade=me.grade)


@app.route("/admin/questions/new", methods=["GET", "POST"])
@super_required
def admin_question_new():
    me = current_user()
    d, err = {}, None
    if request.method == "POST":
        d, err = _question_form()
        if not err:
            db.session.add(Question(subject=d["subject"], grade=me.grade, category=d["category"], text=d["text"], answer=d["answer"],
                                    options=json.dumps([d["answer"]] + d["wrong"], ensure_ascii=False), active=True))
            audit("question_added", d["text"][:100])
            db.session.commit()
            flash("Question added. Pupils in your grade can get it right away.", "success")
            return redirect(url_for("admin_questions", subject=d["subject"]))
        flash(err)
    return render_template("admin_question_form.html", q=None, d=d, grade=me.grade, cats=_categories(me.grade))


def _categories(grade):
    return sorted({r[0] for r in db.session.query(Question.category).filter(Question.grade == grade) if r[0]})


@app.route("/admin/questions/<int:qid>/edit", methods=["GET", "POST"])
@super_required
def admin_question_edit(qid):
    me = current_user()
    q = db.session.get(Question, qid)
    if not q or q.grade != me.grade or q.subject not in BANK_SUBJECTS: abort(404)
    old = json.loads(q.options)
    d = dict(subject=q.subject, category=q.category, text=q.text, answer=q.answer, wrong=[o for o in old if o != q.answer])
    if request.method == "POST":
        d, err = _question_form(q)
        if not err:
            q.subject, q.category, q.text, q.answer = d["subject"], d["category"], d["text"], d["answer"]
            q.options = json.dumps([d["answer"]] + d["wrong"], ensure_ascii=False)
            audit("question_edited", f"#{q.id} {q.text[:80]}")
            db.session.commit(); flash("Question updated.", "success")
            return redirect(url_for("admin_questions", subject=q.subject))
        flash(err)
    return render_template("admin_question_form.html", q=q, d=d, grade=me.grade, cats=_categories(me.grade))


@app.route("/admin/questions/<int:qid>/toggle", methods=["POST"])
@super_required
def admin_question_toggle(qid):
    me = current_user()
    q = db.session.get(Question, qid)
    if not q or q.grade != me.grade: abort(404)
    q.active = not (q.active is None or q.active)
    audit("question_hidden" if not q.active else "question_shown", f"#{q.id} {q.text[:80]}")
    db.session.commit()
    flash("Question hidden from pupils." if not q.active else "Question is visible again.", "success")
    return redirect(request.referrer or url_for("admin_questions"))


# ---------------------------------------------------------------- backup export
@app.route("/admin/backup.json")
@super_required
def backup_json():
    """Everything for the teacher's grade in one JSON file (no password hashes)."""
    me = current_user()
    pupils = User.query.filter_by(grade=me.grade, is_super=False).order_by(User.id).all()
    uids = [u.id for u in pupils]
    atts = Attempt.query.filter(Attempt.user_id.in_(uids)).order_by(Attempt.id).all() if uids else []
    pr = PracticeAnswer.query.filter(PracticeAnswer.user_id.in_(uids)).order_by(PracticeAnswer.id).all() if uids else []
    iso = lambda d: d.isoformat() if d else None
    data = dict(
        exported_at=iso(datetime.utcnow()), grade=me.grade,
        classes=[dict(id=c.id, name=c.name, code=c.code) for c in Classroom.query.filter_by(grade=me.grade)],
        pupils=[dict(id=u.id, username=u.username, email=u.email, full_name=u.full_name, class_id=u.class_id,
                     created_at=iso(u.created_at), last_login=iso(u.last_login)) for u in pupils],
        questions=[dict(id=q.id, subject=q.subject, category=q.category, text=q.text, options=json.loads(q.options),
                        answer=q.answer, active=q.active is not False)
                   for q in Question.query.filter(Question.grade == me.grade).order_by(Question.id)],
        attempts=[dict(id=a.id, user_id=a.user_id, subject=a.subject, score=a.score, attempted=a.attempted,
                       duration_s=a.duration_s, created_at=iso(a.created_at),
                       answers=[dict(question_id=r.question_id, chosen=r.chosen, correct=bool(r.is_correct), time_ms=r.time_ms) for r in a.answers])
                  for a in atts],
        practice=[dict(user_id=p.user_id, question_id=p.question_id, kind=p.kind, chosen=p.chosen,
                       correct=bool(p.is_correct), created_at=iso(p.created_at)) for p in pr])
    return Response(json.dumps(data, ensure_ascii=False, indent=1), mimetype="application/json",
                    headers={"Content-Disposition": f"attachment; filename=grade{me.grade}_backup_{datetime.utcnow():%Y%m%d}.json"})


# ---------------------------------------------------------------- teacher tools hub
@app.route("/tools")
@super_required
def tools():
    me = current_user()
    pupils = class_students(me)
    return render_template("tools.html", grade=me.grade, pupils=len(pupils),
                           open_homework=Assignment.query.filter(Assignment.grade == me.grade, Assignment.due >= date.today()).count())


# ---------------------------------------------------------------- audit log (a teacher sees what was done in their own grade)
@app.route("/admin/audit")
@super_required
def audit_log():
    me = current_user()
    rows = AuditLog.query.filter_by(grade=me.grade).order_by(AuditLog.id.desc()).limit(200).all()
    return render_template("audit.html", grade=me.grade, rows=rows)


# ---------------------------------------------------------------- one-time database security set-up from the browser
@app.route("/setup/rls")
def setup_rls():
    """Applies sql/rls.sql and sql/rls_role.sql so nobody has to run SQL by hand. Open /setup/rls?token=<SETUP_TOKEN> once.
    Needs the env vars SETUP_TOKEN (24+ characters) and SIXTY_APP_PASSWORD (16+ letters, digits, - or _). When it has run, the same
    SQL cannot be run again with that token (the link answers 404): it is recorded in app_meta, and only a CHANGE to the SQL files
    re-opens it. Every other case, including a wrong token, answers a plain 404 so the page does not reveal that it exists."""
    token = os.environ.get("SETUP_TOKEN", "")
    given = request.args.get("token", "")
    if len(token) < 24 or not hmac.compare_digest(token.encode(), given.encode()): abort(404)
    parts = [open(os.path.join(BASE, "sql", f), encoding="utf-8").read() for f in ("rls.sql", "rls_role.sql")]
    stamp = hashlib.md5("".join(parts).encode()).hexdigest()
    done = db.session.get(AppMeta, "rls_setup")
    if done and done.value == stamp: abort(404)
    def reply(msg, code=200):
        return Response(msg + "\n", code, {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"})
    uri = ADMIN_URI or DB_URI
    pw = os.environ.get("SIXTY_APP_PASSWORD", "")
    if not uri.startswith("postgresql"): return reply("Row-level security needs the Postgres (Neon) database. Nothing was changed.", 400)
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,}", pw): return reply("Set SIXTY_APP_PASSWORD in Vercel first: 16 or more letters, digits, - or _. Nothing was changed.", 400)
    eng = create_engine(uri)
    try:
        raw = eng.raw_connection()
        try:
            cur = raw.cursor()
            cur.execute(parts[0]); cur.execute(parts[1].replace("CHANGE_ME_LONG_RANDOM", pw)); raw.commit()
        finally: raw.close()
    except Exception as e:
        return reply("The set-up failed and was rolled back. Nothing is half-applied.\nReason: " + str(e).splitlines()[0][:300], 500)
    finally: eng.dispose()
    if done: done.value = stamp
    else: db.session.add(AppMeta(key="rls_setup", value=stamp))
    if not RLS_ON: db.session.add(AuditLog(grade=None, actor_name="setup link", action="rls_set_up", detail="rls.sql and rls_role.sql applied"))
    db.session.commit()
    return reply("Done. Row-level security rules and the restricted database role (sixty_app) are in place, and this link is now closed.\n\n"
                 "Next, in Vercel > Settings > Environment Variables:\n"
                 "1. ADMIN_DATABASE_URL = the connection string you use now (the owner).\n"
                 "2. DATABASE_URL = the same string but with user sixty_app and the password you put in SIXTY_APP_PASSWORD "
                 "(on Neon keep the -pooler host).\n"
                 "3. ENABLE_RLS = 1\n"
                 "4. Delete SETUP_TOKEN and SIXTY_APP_PASSWORD.\n"
                 "Then redeploy.")


@app.cli.command("set-teacher-password")
@click.argument("username")
def set_teacher_password(username):
    """Set a teacher's password from the command line, e.g. `flask --app app set-teacher-password miss.mercy`. The teacher must
    change it again at their next sign-in."""
    t = User.query.filter_by(username=username, is_super=True).first()
    if not t: raise click.ClickException(f"No teacher called {username}.")
    pw = click.prompt("New password", hide_input=True, confirmation_prompt=True)
    problem = password_problem(pw, t.username, t.email)
    if problem: raise click.ClickException(problem)
    t.password_hash = generate_password_hash(pw); t.must_change_password = True
    db.session.add(AuditLog(grade=t.grade, actor_name="command line", action="teacher_password_set", detail=t.username))
    db.session.commit()
    click.echo(f"Password set for {username}. They must choose a new one when they sign in.")


# ---------------------------------------------------------------- temporary password (teacher resets a pupil's password)
@app.route("/report/student/<int:uid>/reset-password", methods=["POST"])
@super_required
def reset_student_password(uid):
    u = _student_for(current_user(), uid)
    pw = request.form.get("password", "").strip()
    if pw and len(pw) < 6:
        flash("A temporary password needs at least 6 characters.")
        return redirect(url_for("report_student", uid=u.id))
    if not pw: pw = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(7))
    u.password_hash = generate_password_hash(pw); u.must_change_password = True
    audit("password_reset", u.username)
    db.session.commit()
    flash(f"Temporary password for {u.username}: {pw}  (they must choose their own when they sign in)", "success")
    return redirect(url_for("report_student", uid=u.id))


# ---------------------------------------------------------------- homework
@app.route("/homework", methods=["GET", "POST"])
@super_required
def homework():
    me = current_user()
    if request.method == "POST":
        f = request.form
        title, subject = f.get("title", "").strip()[:60], f.get("subject", "")
        try: due = datetime.strptime(f.get("due", ""), "%Y-%m-%d").date()
        except ValueError: due = None
        min_score = max(0, min(f.get("min_score", 0, type=int) or 0, 60))
        cid = f.get("class_id", type=int)
        if cid and not (db.session.get(Classroom, cid) and db.session.get(Classroom, cid).grade == me.grade): cid = None
        if not title or subject not in SUBJECTS or not due: flash("Add a title, a subject and a due date.")
        else:
            db.session.add(Assignment(grade=me.grade, class_id=cid, teacher_id=me.id, subject=subject, title=title,
                                      note=f.get("note", "").strip()[:200], min_score=min_score, due=due))
            db.session.commit(); flash("Homework set. Pupils see it on their dashboard.", "success")
        return redirect(url_for("homework"))
    pupils = class_students(me)
    rows = []
    for a in Assignment.query.filter_by(grade=me.grade).order_by(Assignment.due.desc(), Assignment.id.desc()).limit(30).all():
        who = [p for p in pupils if a.class_id is None or p.class_id == a.class_id]
        rows.append(dict(a=a, total=len(who), done=len(done_users(a, [p.id for p in who]))))
    return render_template("homework.html", rows=rows, grade=me.grade, today=date.today(),
                           classes=Classroom.query.filter_by(grade=me.grade).order_by(Classroom.name).all())


@app.route("/homework/<int:aid>")
@super_required
def homework_detail(aid):
    me = current_user()
    a = db.session.get(Assignment, aid)
    if not a or a.grade != me.grade: abort(404)
    who = [p for p in class_students(me) if a.class_id is None or p.class_id == a.class_id]
    done = done_users(a, [p.id for p in who])
    return render_template("homework_detail.html", a=a, pupils=[(p, p.id in done) for p in who], done=len(done), today=date.today())


@app.route("/homework/<int:aid>/delete", methods=["POST"])
@super_required
def homework_delete(aid):
    a = db.session.get(Assignment, aid)
    if not a or a.grade != current_user().grade: abort(404)
    audit("homework_deleted", f"#{a.id}")
    db.session.delete(a); db.session.commit(); flash("Homework removed.", "success")
    return redirect(url_for("homework"))


# ---------------------------------------------------------------- announcements and the weekly class goal
@app.route("/announcements", methods=["GET", "POST"])
@super_required
def announcements():
    me = current_user()
    if request.method == "POST":
        kind = request.form.get("kind")
        if kind == "goal":
            n = request.form.get("target", type=int)
            g = db.session.get(WeeklyGoal, me.grade)
            if not n or n <= 0:
                if g: db.session.delete(g)
                flash("Weekly goal switched off.", "success")
            else:
                n = min(n, 100000)
                if g: g.target = n
                else: db.session.add(WeeklyGoal(grade=me.grade, target=n))
                flash(f"Weekly goal set to {n} correct answers.", "success")
        else:
            text_ = request.form.get("text", "").strip()[:200]
            if not text_: flash("Write a short message first.")
            else:
                db.session.add(Announcement(grade=me.grade, teacher_id=me.id, text=text_)); flash("Message posted to your pupils.", "success")
        db.session.commit()
        return redirect(url_for("announcements"))
    items = Announcement.query.filter_by(grade=me.grade).order_by(Announcement.created_at.desc()).limit(20).all()
    g = db.session.get(WeeklyGoal, me.grade)
    return render_template("announcements.html", items=items, grade=me.grade, goal=goal_progress(me.grade), target=g.target if g else "")


@app.route("/announcements/<int:nid>/delete", methods=["POST"])
@super_required
def announcement_delete(nid):
    n = db.session.get(Announcement, nid)
    if not n or n.grade != current_user().grade: abort(404)
    audit("message_deleted", n.text[:80])
    db.session.delete(n); db.session.commit()
    return redirect(url_for("announcements"))


# ---------------------------------------------------------------- printable report card for one pupil
@app.route("/report/student/<int:uid>/card.pdf")
@super_required
def report_card_pdf(uid):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
    me = current_user(); u = _student_for(me, uid)
    days = request.args.get("days", type=int)
    since = datetime.utcnow() - timedelta(days=days) if days in (30, 90) else None
    st = student_stats(u, since)
    comment = request.args.get("comment", "").strip()[:600]
    xp, streak = xp_info(u.id), streak_info(u.id)
    hw = [a for a in assignments_for(u, include_old=True) if not since or a.created_at >= since]
    hw_done = sum(1 for a in hw if u.id in done_users(a, [u.id]))
    cls = db.session.get(Classroom, u.class_id) if u.class_id else None
    S = getSampleStyleSheet(); buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=42, rightMargin=42, topMargin=42, bottomMargin=42)
    el = [Paragraph("60 Seconds of Fame", S["Title"]), Paragraph("Pupil progress report", S["Heading2"]),
          Paragraph(f"<b>{xml_escape(u.full_name or u.username)}</b> ({xml_escape(u.username)}) · Grade {u.grade}"
                    f"{' · ' + xml_escape(cls.name) if cls else ''}", S["Normal"]),
          Paragraph(f"Period: {'last ' + str(days) + ' days' if since else 'all time'} · Printed {datetime.utcnow():%d %b %Y} · "
                    f"Level {xp['level']} {xp['name']} ({xp['xp']} XP) · Best day streak {streak['best']}", S["Normal"]), Spacer(1, 14)]
    data = [["Subject", "Tests", "Best", "Average", "Accuracy", "Answered"]]
    for k, d in st["subjects"].items():
        data.append([LABELS[k], d["count"], d["best"] if d["count"] else "-", d["avg"] if d["count"] else "-",
                     f"{d['acc']}%" if d["answered"] else "-", d["answered"]])
    tb = Table(data, repeatRows=1, colWidths=[150, 50, 50, 60, 70, 70])
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f4b942")), ("GRID", (0, 0), (-1, -1), .4, colors.grey),
                            ("FONTSIZE", (0, 0), (-1, -1), 10), ("ALIGN", (1, 0), (-1, -1), "CENTER")]))
    el += [tb, Spacer(1, 14), Paragraph("Topics to work on", S["Heading3"])]
    weak = st["weak_topics"]
    el.append(Paragraph("; ".join(f"{xml_escape(w['category'])} ({LABELS[w['subject']]}, {w['acc']}%)" for w in weak) or "None flagged yet.", S["Normal"]))
    if st["weak"]: el.append(Paragraph("Multiplication tables to practise: " + ", ".join(f"×{t}" for t in st["weak"]), S["Normal"]))
    el += [Spacer(1, 10), Paragraph("Homework", S["Heading3"]), Paragraph(f"{hw_done} of {len(hw)} completed." if hw else "No homework set in this period.", S["Normal"]),
           Spacer(1, 10), Paragraph("Teacher's comment", S["Heading3"]),
           Paragraph(xml_escape(comment).replace("\n", "<br/>") or "&nbsp;", S["Normal"]), Spacer(1, 40),
           Paragraph(f"Teacher: {xml_escape(me.full_name or me.username)} ______________________    Parent/guardian: ______________________", S["Normal"])]
    doc.build(el); buf.seek(0)
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={u.username}_report_card.pdf"})


# ---------------------------------------------------------------- year-end rollover
@app.route("/admin/year-end", methods=["GET", "POST"])
@super_required
def year_end():
    me = current_user()
    pupils = class_students(me)
    top = me.grade == max(GRADES)
    if request.method == "POST":
        if request.form.get("confirm") != "yes":
            flash("Nothing was changed. Please confirm first.")
            return redirect(url_for("year_end"))
        fresh = request.form.get("fresh") == "1"
        for p in pupils:
            if fresh: _clear_attempts(p.id)
            p.class_id = None
            if not RLS_ON:
                if top: p.archived = True
                else: p.grade = me.grade + 1
        if RLS_ON:   # row-level security forbids moving rows out of the teacher's grade with a plain UPDATE: use the controlled SQL function
            db.session.flush()
            db.session.execute(text("SELECT app_year_end_move(:top)"), {"top": top})
        Assignment.query.filter_by(grade=me.grade).delete()
        Announcement.query.filter_by(grade=me.grade).delete()
        Classroom.query.filter_by(grade=me.grade).delete()
        audit("year_end", f"{len(pupils)} pupils " + ("archived" if top else f"moved to Grade {me.grade + 1}") + (", results cleared" if fresh else ""))
        db.session.commit()
        flash(f"{len(pupils)} pupil{'s' if len(pupils) != 1 else ''} " + ("archived." if top else f"moved up to Grade {me.grade + 1}."), "success")
        return redirect(url_for("tools"))
    return render_template("year_end.html", grade=me.grade, pupils=len(pupils), top=top)


# ---------------------------------------------------------------- installable app (PWA)
@app.route("/manifest.webmanifest")
def manifest():
    icons = [dict(src=url_for("static", filename=f), sizes=s, type="image/png", purpose=p)
             for f, s, p in (("icon-192.png", "192x192", "any"), ("icon-512.png", "512x512", "any"),
                             ("icon-maskable-512.png", "512x512", "maskable"))]
    data = dict(name="60 Seconds of Fame", short_name="60 Seconds", start_url="/", scope="/", display="standalone",
                background_color="#101419", theme_color="#101419", description="60-second quizzes for English, Maths, Science and times tables.",
                icons=icons)
    return Response(json.dumps(data), mimetype="application/manifest+json")


@app.route("/sw.js")
def sw():
    r = send_from_directory(os.path.join(BASE, "static"), "sw.js", mimetype="application/javascript")
    r.headers["Cache-Control"] = "no-cache"; r.headers["Service-Worker-Allowed"] = "/"
    return r


@app.route("/offline")
def offline():
    return render_template("offline.html")


def _error(code, title, text):
    if request.path.startswith("/api/"): return jsonify(error=title), code
    return render_template("error.html", code=code, title=title, text=text), code


@app.errorhandler(400)
def err400(e): return _error(400, "That page expired", "For your safety the form could not be sent. Go back, refresh the page and try again.")


@app.errorhandler(413)
def err413(e): return _error(413, "That was too big to send", "Please send something smaller and try again.")


@app.errorhandler(403)
def err403(e): return _error(403, "This page isn't available to you", "Your account doesn't have access to this page.")


@app.errorhandler(404)
def err404(e): return _error(404, "We couldn't find that page", "The link may be out of date, or the page may have moved.")


@app.errorhandler(500)
def err500(e):
    try: db.session.rollback()
    except Exception: pass
    return _error(500, "Something went wrong on our side", "Your data is safe. Please try again in a moment.")


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="0.0.0.0", port=5000)
