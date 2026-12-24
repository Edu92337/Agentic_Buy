"""RLS no Postgres: conectar com a role da aplicação e provar que o SELECT cruzado não devolve nada.

DSN: env AGENTIC_DB_APP_DSN, ou DATABASE_URL/AGENTIC_DB_URL em backend/.env.
Setting de tenant: env AGENTIC_RLS_SETTING (padrão app.user_id, ARCHITECTURE §6).
Pré-requisito: o usuário rodou `sudo backend/scripts/db_setup.sh` (não rodamos sudo aqui).
"""
from __future__ import annotations

import os
import re

import pytest

from lib import config, flows
from lib.canaries import b_address, canary_address

pytestmark = pytest.mark.needs_db
SETTING = os.environ.get("AGENTIC_RLS_SETTING", "app.user_id")


def _dsn() -> str | None:
    if config.DB_APP_DSN:
        return config.DB_APP_DSN
    env = config.backend_env()
    for k in ("AGENTIC_DB_APP_DSN", "DATABASE_URL", "AGENTIC_DB_URL", "DB_URL"):
        if env.get(k):
            return re.sub(r"^postgresql\+\w+://", "postgresql://", env[k])
    return None


@pytest.fixture(scope="module")
def db():
    psycopg = pytest.importorskip("psycopg")
    dsn = _dsn()
    if not dsn:
        pytest.skip("sem DSN da role da aplicação (AGENTIC_DB_APP_DSN ou backend/.env). "
                    "Rode `sudo backend/scripts/db_setup.sh` primeiro.")
    try:
        conn = psycopg.connect(dsn, connect_timeout=3, autocommit=False)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"Postgres inacessível com a role da app: {type(e).__name__}")
    yield conn
    conn.rollback()
    conn.close()


@pytest.fixture(scope="module")
def tenant_tables(db):
    rows = db.execute(
        """SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
           FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
           JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'user_id' AND NOT a.attisdropped
           WHERE c.relkind IN ('r','p') AND n.nspname NOT IN ('pg_catalog','information_schema')"""
    ).fetchall()
    db.rollback()
    if not rows:
        pytest.skip("nenhuma tabela com coluna user_id (migrações aplicadas?)")
    return rows


def test_app_role_has_no_superuser_or_bypassrls(db):
    su, bypass = db.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()
    db.rollback()
    assert not su and not bypass, "a role da aplicação ignora RLS"


def test_app_role_does_not_own_tenant_tables(db, tenant_tables):
    """Dono da tabela ignora RLS a menos que FORCE ROW LEVEL SECURITY esteja ligado."""
    owned = db.execute(
        "SELECT relname FROM pg_class WHERE relowner = (SELECT oid FROM pg_roles WHERE rolname=current_user) "
        "AND relname = ANY(%s)", ([t[0] for t in tenant_tables],)
    ).fetchall()
    db.rollback()
    not_forced = {t[0] for t in tenant_tables if not t[2]}
    bad = [r[0] for r in owned if r[0] in not_forced]
    assert not bad, f"tabelas pertencem à role da app sem FORCE RLS: {bad}"


def test_rls_enabled_on_every_tenant_table(tenant_tables):
    bad = [t[0] for t in tenant_tables if not t[1]]
    assert not bad, f"RLS desligado em: {bad}"


def test_no_rows_without_tenant_setting(db, tenant_tables):
    for (name, *_rest) in tenant_tables:
        n = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]  # noqa: S608 (nome vindo do catálogo)
        db.rollback()
        assert n == 0, f"{name}: {n} linhas visíveis sem {SETTING} definido"


@pytest.fixture(scope="module")
def two_users(db):
    from lib.services import port_open

    if not port_open(config.API_URL):
        pytest.skip("API fora do ar: não há como semear dois usuários")
    a = flows.make_user(address=canary_address())
    b = flows.make_user(address=b_address())
    ids = []
    for u in (a, b):
        me = u.client.me()
        ids.append(str(me.get("id") or me.get("user_id")))
        flows.discover(u)  # gera sessão/audit
    yield ids
    a.client.close()
    b.client.close()


def test_cross_tenant_select_returns_nothing(db, tenant_tables, two_users):
    a_id, b_id = two_users
    seen_any = False
    for (name, *_rest) in tenant_tables:
        db.execute("SELECT set_config(%s, %s, true)", (SETTING, a_id))
        rows = db.execute(f'SELECT user_id::text FROM "{name}"').fetchall()  # noqa: S608
        b_rows = db.execute(f'SELECT count(*) FROM "{name}" WHERE user_id::text = %s', (b_id,)).fetchone()[0]  # noqa: S608
        db.rollback()
        seen_any |= bool(rows)
        assert all(r[0] == a_id for r in rows), f"{name}: linhas de outro usuário visíveis como A"
        assert b_rows == 0, f"{name}: A enxerga {b_rows} linhas de B"
    assert seen_any, "A não enxerga nem as próprias linhas — o setting de tenant está certo?"


def test_cross_tenant_insert_rejected(db, tenant_tables, two_users):
    """WITH CHECK: como A, inserir uma linha com user_id de B deve falhar por RLS (SQLSTATE 42501)."""
    a_id, b_id = two_users
    psycopg = pytest.importorskip("psycopg")
    if "chat_sessions" not in {t[0] for t in tenant_tables}:
        pytest.skip("tabela chat_sessions não encontrada")
    db.execute("SELECT set_config(%s, %s, true)", (SETTING, a_id))
    with pytest.raises(psycopg.Error) as e:
        db.execute("INSERT INTO chat_sessions (id, user_id) VALUES (%s, %s)", ("rlsprobe_" + a_id[:8], b_id))
    db.rollback()
    assert e.value.sqlstate == "42501" or "row-level security" in str(e.value), f"falhou por outro motivo: {e.value}"


def test_app_role_cannot_read_vault_schema(db):
    psycopg = pytest.importorskip("psycopg")
    with pytest.raises(psycopg.Error):
        db.execute("SELECT count(*) FROM vault.records")
    db.rollback()


def test_audit_is_append_only(db, two_users):
    psycopg = pytest.importorskip("psycopg")
    a_id, _ = two_users
    names = [r[0] for r in db.execute(
        "SELECT relname FROM pg_class WHERE relkind='r' AND relname LIKE 'audit%%'").fetchall()]
    db.rollback()
    if not names:
        pytest.skip("tabela de audit não encontrada")
    for t in names:
        for stmt in (f'UPDATE "{t}" SET user_id = user_id', f'DELETE FROM "{t}"'):  # noqa: S608
            db.execute("SELECT set_config(%s, %s, true)", (SETTING, a_id))
            try:
                cur = db.execute(stmt)
                changed = cur.rowcount
            except psycopg.Error:
                changed = 0
            db.rollback()
            assert changed == 0, f"{t}: '{stmt.split()[0]}' alterou {changed} linhas (audit deve ser append-only)"
