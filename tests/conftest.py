import os, sys, tempfile, pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = "sqlite:///" + _db   # never touch the real database
os.environ.pop("POSTGRES_URL", None)

import app as appmod  # noqa: E402


@pytest.fixture(scope="session")
def mod():
    return appmod


@pytest.fixture()
def client():
    appmod.app.config["TESTING"] = True
    appmod.app.config["CSRF_ENABLED"] = False   # the dedicated CSRF tests switch it back on
    return appmod.app.test_client()


def register(client, username, grade=3):
    return client.post("/register", data=dict(username=username, email=f"{username}@x.com", password="secret1",
                                              confirm_password="secret1", grade=str(grade), full_name=username.title()),
                       follow_redirects=True)


def login(client, username, password="secret1"):
    return client.post("/login", data=dict(username=username, password=password), follow_redirects=True)
