"""Row-Level Security and audit immutability against the real database (skipped without Postgres)."""

from __future__ import annotations

import uuid

import psycopg
import pytest

from api import repo
from common.settings import get_settings
from db.pool import Database

pytestmark = pytest.mark.db


def test_app_roles_are_not_privileged():
    with psycopg.connect(get_settings().database_url) as c:
        row = c.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()
    assert row == (False, False)


def test_rls_isolates_users():
    a = repo.create_user(f"a-{uuid.uuid4().hex[:8]}@t.io", None)
    b = repo.create_user(f"b-{uuid.uuid4().hex[:8]}@t.io", None)
    repo.create_chat_session(a, "ses_rls_" + uuid.uuid4().hex[:8])
    repo.audit(a, "test", {"x": 1})
    db = repo.db()
    with db.tx(b) as conn:
        assert conn.execute("SELECT count(*) AS n FROM chat_sessions WHERE user_id=%s", (a,)).fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM audit_log").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"] == 1
    with db.tx(None) as conn:
        assert conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.tx(b) as conn:
        conn.execute("INSERT INTO memory_items(id,user_id,kind,value,source,message_id)"
                     " VALUES ('m1',%s,'shoe_size','42','user_turn','m_x')", (a,))


def test_audit_chain_and_append_only():
    u = repo.create_user(f"c-{uuid.uuid4().hex[:8]}@t.io", None)
    repo.audit(u, "e1", {"a": 1})
    repo.audit(u, "e2", {"b": "ç"})
    events = repo.list_audit(u)
    assert repo.verify_chain(u, events)
    with pytest.raises(psycopg.errors.Error), repo.db().tx(u) as conn:
        conn.execute("UPDATE audit_log SET payload='{}' WHERE user_id=%s", (u,))
    with pytest.raises(psycopg.errors.Error), repo.db().tx(u) as conn:
        conn.execute("DELETE FROM audit_log WHERE user_id=%s", (u,))
    tampered = [dict(events[0], payload={"a": 2}), events[1]]
    assert not repo.verify_chain(u, tampered)


def test_vault_schema_not_reachable_by_app_and_vault_cannot_read_orders():
    u = repo.create_user(f"d-{uuid.uuid4().hex[:8]}@t.io", None)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), repo.db().tx(u) as conn:
        conn.execute("SELECT * FROM vault.records")
    vdb = Database(get_settings().vault_database_url, "vault-test")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), vdb.tx(u) as conn:
        conn.execute("SELECT * FROM orders")
    vdb.close()
