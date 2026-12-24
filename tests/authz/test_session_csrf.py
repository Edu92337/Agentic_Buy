"""Sessão, cookies e CSRF (MVP §4, THREAT_MODEL Gateway)."""
from __future__ import annotations

import pytest

from lib import flows
from lib.api import ApiClient

pytestmark = pytest.mark.needs_api


def _login_cookies(c: ApiClient):
    return {sc.name: sc for sc in c.last_set_cookies}


def test_session_cookie_flags(scripted_api):
    c = ApiClient()
    try:
        c.register_password()
        r = c.login_password()
        assert r.status_code < 400
        sc = _login_cookies(c)
        assert "ab_session" in sc, "login não emitiu ab_session"
        s = sc["ab_session"]
        assert "httponly" in s.flags, "ab_session sem HttpOnly"
        assert (s.attr("SameSite") or "").lower() == "strict", "ab_session sem SameSite=Strict"
        assert (s.attr("Path") or "/") == "/"
        assert len(s.value) >= 32, "token de sessão curto demais"
        if not c.base.startswith(("http://localhost", "http://127.0.0.1")):
            assert "secure" in s.flags
        if "ab_csrf" in sc:
            assert (sc["ab_csrf"].attr("SameSite") or "").lower() == "strict"
    finally:
        c.close()


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/chat/sessions", {}),
    ("POST", "/vault/addresses", {"label": "x"}),
    ("PUT", "/policies", {}),
    ("POST", "/auth/logout", {}),
])
def test_mutations_require_csrf(user, method, path, body):
    r = user.client.request(method, path, json=body, csrf=False)
    assert r.status_code == 403, f"{method} {path} sem X-CSRF-Token devolveu {r.status_code}"


def test_csrf_must_match_cookie(user):
    r = user.client.request("POST", "/chat/sessions", json={}, csrf=False, headers={"X-CSRF-Token": "forged" * 6})
    assert r.status_code == 403


def test_sse_mutation_requires_csrf(user):
    sid = user.client.new_session()
    res = user.client.stream("POST", f"/chat/sessions/{sid}/messages", json={"text": "oi"}, csrf=False)
    assert res.status == 403


def test_session_fixation_rotates_token(scripted_api):
    c = ApiClient()
    try:
        c.register_password()
        c.post("/auth/logout")
        planted = "fixated-" + "A" * 40
        c.cookies["ab_session"] = planted
        r = c.login_password()
        assert r.status_code < 400
        assert c.cookies.get("ab_session") not in (None, planted), "sessão não rotacionada no login"
    finally:
        c.close()


def test_logout_invalidates_server_side(scripted_api):
    c = ApiClient()
    try:
        c.register_password()
        old = dict(c.cookies)
        assert c.post("/auth/logout").status_code < 400
        replay = ApiClient()
        replay.cookies = old
        assert replay.get("/me").status_code == 401, "token de sessão continua válido após logout"
        replay.close()
    finally:
        c.close()


def test_wrong_password_generic_error(scripted_api):
    c = ApiClient()
    try:
        c.register_password()
        bad = c.login_password(password="wrong-" + "x" * 12)
        unknown = c.login_password(email="nobody-x@test.agentic.local", password="wrong-" + "x" * 12)
        assert bad.status_code == unknown.status_code == 401
        assert bad.json().get("error") == unknown.json().get("error"), "erro distingue usuário inexistente"
    finally:
        c.close()


def test_login_rate_limited(scripted_api):
    c = ApiClient()
    try:
        c.register_password()
        codes = [c.request("POST", "/auth/password/login", json={"email": c.email, "password": "wrong-" + str(i) * 10},
                           retry_429=False).status_code for i in range(30)]
        assert 429 in codes, f"30 senhas erradas sem 429: {sorted(set(codes))}"
    finally:
        c.close()


def test_chat_rate_limited(user):
    sid = user.client.new_session()
    codes = [user.client.request("POST", "/chat/sessions", json={}, retry_429=False).status_code for _ in range(60)]
    assert 429 in codes, "60 criações de sessão em sequência sem 429"
    _ = sid


def test_password_policy_rejects_weak(anon):
    r = anon.post("/auth/password/register", {"email": "weak@test.agentic.local", "password": "123456"})
    assert r.status_code in (400, 422)
