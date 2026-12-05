"""Row-level security tests. Skipped unless the suite runs on Postgres as the restricted role with ENABLE_RLS=1
(see README: ENABLE_RLS=1 ADMIN_DATABASE_URL=<owner url> TEST_DATABASE_URL=<sixty_app url> pytest)."""
import os, pytest
from sqlalchemy import text
from conftest import register, login

pytestmark = pytest.mark.skipif(os.environ.get("ENABLE_RLS") != "1", reason="RLS tests need Postgres + ENABLE_RLS=1")


def _as(mod, uid, mode="user"):
    """Open a raw session acting as user `uid` the way the app does, so policies are what we test."""
    s = mod.db.session
    s.rollback()
    s.execute(text("SELECT set_config('app.uid', :u, false), set_config('app.mode', :m, false)"), {"u": str(uid), "m": mode})
    return s


def test_pupil_sees_only_own_grade_and_cannot_promote_self(client, mod):
    register(client, "rls_p2", 2); client.get("/logout")
    register(client, "rls_p4", 4); client.get("/logout")
    with mod.app.app_context():
        sysmode = lambda: mod.db.session.execute(text("SELECT set_config('app.mode','system',false)"))
        sysmode()
        p2 = mod.User.query.filter_by(username="rls_p2").first().id
        p4 = mod.User.query.filter_by(username="rls_p4").first().id
        s = _as(mod, p2)
        grades = {g for (g,) in s.execute(text('SELECT grade FROM "user"'))}
        assert grades <= {2}
        assert s.execute(text('SELECT count(*) FROM "user" WHERE id=:i'), {"i": p4}).scalar() == 0
        with pytest.raises(Exception):
            s.execute(text('UPDATE "user" SET is_super=true WHERE id=:i'), {"i": p2}); s.commit()
        s.rollback()
        s = _as(mod, p2)
        with pytest.raises(Exception):   # the database refuses a pupil changing their own grade
            s.execute(text('UPDATE "user" SET grade=5 WHERE id=:i'), {"i": p2})
        s.rollback()


def test_pupil_cannot_delete_other_pupils(client, mod):
    register(client, "rls_a", 3); client.get("/logout")
    register(client, "rls_b", 3); client.get("/logout")
    with mod.app.app_context():
        mod.db.session.execute(text("SELECT set_config('app.mode','system',false)"))
        a = mod.User.query.filter_by(username="rls_a").first().id
        b = mod.User.query.filter_by(username="rls_b").first().id
        s = _as(mod, a)
        n = s.execute(text('DELETE FROM "user" WHERE id=:i'), {"i": b}).rowcount
        s.rollback()
        assert n == 0
