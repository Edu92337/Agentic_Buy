"""Data access for the api (role ab_app). All queries are parametrized; all user data is RLS-scoped."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from common.canonical import GENESIS_HASH, chain_hash
from common.settings import get_settings
from db.pool import Database

SESSION_TTL = timedelta(hours=12)

_db: Database | None = None


def db() -> Database:
    global _db
    if _db is None:
        _db = Database(get_settings().database_url, "api")
    return _db


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


# ---------------------------------------------------------------- users / auth
def find_user_by_email(email: str) -> dict[str, Any] | None:
    with db().tx(None) as conn:
        row = conn.execute("SELECT * FROM auth_find_user_by_email(%s)", (email.lower(),)).fetchone()
    return dict(row) if row else None


def credential_owner(cred_id: bytes) -> str | None:
    with db().tx(None) as conn:
        row = conn.execute("SELECT auth_find_credential_owner(%s) AS uid", (cred_id,)).fetchone()
    return str(row["uid"]) if row and row["uid"] else None


def create_user(email: str, password_hash: str | None) -> str:
    uid = str(uuid.uuid4())
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO users(id, email, password_hash) VALUES (%s, %s, %s)",
                     (uid, email.lower(), password_hash))
        conn.execute("INSERT INTO user_policies(user_id) VALUES (%s)", (uid,))
    return uid


def set_password_hash(uid: str, ph: str) -> None:
    with db().tx(uid) as conn:
        conn.execute("UPDATE users SET password_hash=%s WHERE id=%s", (ph, uid))


def get_user(uid: str) -> dict[str, Any] | None:
    with db().tx(uid) as conn:
        row = conn.execute("SELECT id, email, created_at, password_hash IS NOT NULL AS has_password FROM users"
                           " WHERE id=%s", (uid,)).fetchone()
        n = conn.execute("SELECT count(*) AS n FROM webauthn_credentials").fetchone()
    if not row:
        return None
    return {"id": str(row["id"]), "email": row["email"], "has_password": row["has_password"],
            "passkeys": int(n["n"]) if n else 0}


def add_credential(uid: str, cred_id: bytes, public_key: bytes, sign_count: int, transports: list[str]) -> None:
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO webauthn_credentials(id, user_id, public_key, sign_count, transports)"
                     " VALUES (%s,%s,%s,%s,%s)", (cred_id, uid, public_key, sign_count, transports))


def list_credentials(uid: str) -> list[dict[str, Any]]:
    with db().tx(uid) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, public_key, sign_count, transports FROM webauthn_credentials").fetchall()]


def get_credential(uid: str, cred_id: bytes) -> dict[str, Any] | None:
    with db().tx(uid) as conn:
        row = conn.execute("SELECT id, public_key, sign_count FROM webauthn_credentials WHERE id=%s",
                           (cred_id,)).fetchone()
    return dict(row) if row else None


def bump_sign_count(uid: str, cred_id: bytes, count: int) -> None:
    with db().tx(uid) as conn:
        conn.execute("UPDATE webauthn_credentials SET sign_count=%s, last_used_at=now() WHERE id=%s",
                     (count, cred_id))


def create_session(uid: str, webauthn: bool) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO auth_sessions(token_hash, user_id, expires_at, last_webauthn_at)"
                     " VALUES (%s,%s,%s,%s)", (token_hash(token), uid, now + SESSION_TTL, now if webauthn else None))
    return token


def lookup_session(token: str) -> dict[str, Any] | None:
    with db().tx(None) as conn:
        row = conn.execute("SELECT * FROM auth_session_lookup(%s)", (token_hash(token),)).fetchone()
    return dict(row) if row else None


def mark_webauthn(uid: str, token: str) -> None:
    with db().tx(uid) as conn:
        conn.execute("UPDATE auth_sessions SET last_webauthn_at=now() WHERE token_hash=%s", (token_hash(token),))


def revoke_session(uid: str, token: str) -> None:
    with db().tx(uid) as conn:
        conn.execute("UPDATE auth_sessions SET revoked=true WHERE token_hash=%s", (token_hash(token),))


# ---------------------------------------------------------------- chat / intents / orders
def create_chat_session(uid: str, sid: str) -> None:
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO chat_sessions(id, user_id) VALUES (%s,%s)", (sid, uid))


def chat_session_exists(uid: str, sid: str) -> bool:
    with db().tx(uid) as conn:
        return conn.execute("SELECT 1 FROM chat_sessions WHERE id=%s", (sid,)).fetchone() is not None


def set_phase(uid: str, sid: str, phase: str) -> None:
    with db().tx(uid) as conn:
        conn.execute("UPDATE chat_sessions SET phase=%s, updated_at=now() WHERE id=%s", (phase, sid))


def save_intent(uid: str, sid: str, intent_id: str, intent_hash: str, canonical: str, expires_at: int) -> None:
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO checkout_intents(id, user_id, session_id, intent_hash, canonical, expires_at)"
                     " VALUES (%s,%s,%s,%s,%s,to_timestamp(%s))",
                     (intent_id, uid, sid, intent_hash, canonical, expires_at))


def get_intent(uid: str, intent_id: str) -> dict[str, Any] | None:
    with db().tx(uid) as conn:
        row = conn.execute("SELECT id, session_id, intent_hash, canonical, status, extract(epoch from expires_at)"
                           "::bigint AS expires_at FROM checkout_intents WHERE id=%s", (intent_id,)).fetchone()
    return dict(row) if row else None


def set_intent_status(uid: str, intent_id: str, status: str, expect: str | None = None) -> bool:
    with db().tx(uid) as conn:
        if expect:
            cur = conn.execute("UPDATE checkout_intents SET status=%s WHERE id=%s AND status=%s",
                               (status, intent_id, expect))
        else:
            cur = conn.execute("UPDATE checkout_intents SET status=%s WHERE id=%s", (status, intent_id))
        return cur.rowcount == 1


def spent_today(uid: str) -> int:
    with db().tx(uid) as conn:
        row = conn.execute("SELECT coalesce(sum(total_cents),0) AS s FROM orders"
                           " WHERE created_at >= date_trunc('day', now())").fetchone()
    return int(row["s"]) if row else 0


def save_order(uid: str, o: dict[str, Any]) -> None:
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO orders(id, user_id, intent_id, merchant, domain, title, total_cents, eta,"
                     " audit_hash, card_last4) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                     (o["order_id"], uid, o["intent_id"], o["merchant"], o["domain"], o["title"],
                      o["total_cents"], o["eta"], o["audit_hash"], o["card_last4"]))


def list_orders(uid: str) -> list[dict[str, Any]]:
    with db().tx(uid) as conn:
        rows = conn.execute("SELECT id AS order_id, merchant, domain, title, total_cents, eta, audit_hash,"
                            " card_last4, status, extract(epoch from created_at)::bigint*1000 AS created_at"
                            " FROM orders ORDER BY created_at DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


def get_policies(uid: str) -> dict[str, Any]:
    with db().tx(uid) as conn:
        row = conn.execute("SELECT per_purchase_cents, daily_cents, min_trust_score, min_domain_age_days,"
                           " max_price_drift_bps FROM user_policies WHERE user_id=%s", (uid,)).fetchone()
    return dict(row) if row else {}


def put_policies(uid: str, p: dict[str, int]) -> None:
    with db().tx(uid) as conn:
        conn.execute("UPDATE user_policies SET per_purchase_cents=%s, daily_cents=%s, min_trust_score=%s,"
                     " min_domain_age_days=%s, max_price_drift_bps=%s, updated_at=now() WHERE user_id=%s",
                     (p["per_purchase_cents"], p["daily_cents"], p["min_trust_score"],
                      p["min_domain_age_days"], p["max_price_drift_bps"], uid))


def add_memory(uid: str, kind: str, value: str, message_id: str) -> str:
    mid = "mem_" + secrets.token_hex(6)
    with db().tx(uid) as conn:
        conn.execute("INSERT INTO memory_items(id, user_id, kind, value, source, message_id)"
                     " VALUES (%s,%s,%s,%s,'user_turn',%s)", (mid, uid, kind, value, message_id))
    return mid


def list_memory(uid: str) -> list[dict[str, Any]]:
    with db().tx(uid) as conn:
        rows = conn.execute("SELECT id, kind, value, source, message_id, extract(epoch from created_at)::bigint*1000"
                            " AS created_at FROM memory_items ORDER BY created_at").fetchall()
    return [dict(r) for r in rows]


def delete_memory(uid: str, mid: str) -> bool:
    with db().tx(uid) as conn:
        return conn.execute("DELETE FROM memory_items WHERE id=%s", (mid,)).rowcount == 1


# ---------------------------------------------------------------- audit (hash chain per user)
def audit(uid: str, event_type: str, payload: dict[str, Any]) -> str:
    """Append an audit event. hash = SHA-256(prev_hash || canonical_json(event)). Returns the new hash."""
    ts = int(time.time() * 1000)
    with db().tx(uid) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (uid,))
        row = conn.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        prev = str(row["hash"]) if row else GENESIS_HASH
        event = {"user_id": uid, "ts": ts, "type": event_type, "payload": payload}
        h = chain_hash(prev, event)
        conn.execute("INSERT INTO audit_log(user_id, ts, event_type, payload, prev_hash, hash)"
                     " VALUES (%s,%s,%s,%s,%s,%s)", (uid, ts, event_type, json.dumps(payload), prev, h))
    return h


def list_audit(uid: str) -> list[dict[str, Any]]:
    with db().tx(uid) as conn:
        rows = conn.execute("SELECT id, ts, event_type AS type, payload, prev_hash, hash FROM audit_log"
                            " ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def verify_chain(uid: str, events: list[dict[str, Any]]) -> bool:
    prev = GENESIS_HASH
    for e in events:
        expect = chain_hash(prev, {"user_id": uid, "ts": e["ts"], "type": e["type"], "payload": e["payload"]})
        if e["prev_hash"] != prev or e["hash"] != expect:
            return False
        prev = e["hash"]
    return True


UniqueViolation = psycopg.errors.UniqueViolation
