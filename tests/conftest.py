import os, sys, tempfile, pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or "sqlite:///" + _db   # never touch the real database (set TEST_DATABASE_URL to run the suite on a scratch Postgres)
os.environ.pop("POSTGRES_URL", None)
os.environ["TEACHER_INITIAL_PASSWORD"] = "Start-Here-Teacher-1"   # starting password the seeded teachers get in tests

import app as appmod  # noqa: E402


@pytest.fixture(autouse=True)
def offline_password_check(monkeypatch):
    """Tests never call the real breach-check service; individual tests patch this to simulate a leaked password."""
    monkeypatch.setattr(appmod, "_pwned_count", lambda pw: 0)
    appmod.app.config["FORCE_TEACHER_PASSWORD_CHANGE"] = False   # the dedicated test switches it back on


@pytest.fixture(scope="session")
def mod():
    return appmod


@pytest.fixture()
def client():
    appmod.app.config["TESTING"] = True
    appmod.app.config["CSRF_ENABLED"] = False   # the dedicated CSRF tests switch it back on
    return appmod.app.test_client()


def register(client, username, grade=3):
    return client.post("/register", data=dict(username=username, email=f"{username}@x.com", password="BlueMango47x",
                                              confirm_password="BlueMango47x", grade=str(grade), full_name=username.title()),
                       follow_redirects=True)


def login(client, username, password="BlueMango47x"):
    return client.post("/login", data=dict(username=username, password=password), follow_redirects=True)
