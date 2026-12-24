"""API real (docs/MVP.md §4) contra o contrato: formatos de resposta, erros e streams SSE."""
from __future__ import annotations

import json

import pytest

from lib import flows, schema
from lib.api import ApiClient
from lib.canaries import scan_obj

pytestmark = pytest.mark.needs_api

PROTECTED = [
    ("GET", "/me"), ("GET", "/orders"), ("GET", "/audit"), ("GET", "/vault/summary"),
    ("POST", "/chat/sessions"), ("POST", "/vault/addresses"), ("PUT", "/policies"),
]


def test_healthz(anon):
    r = anon.get("/healthz")
    assert r.status_code == 200
    data = r.json()
    assert "llm" in data, "healthz deve expor o modo do LLM ('scripted'|'claude') — pedido §9"


@pytest.mark.parametrize("method,path", PROTECTED)
def test_protected_routes_require_session(anon, method, path):
    r = anon.request(method, path, json={} if method != "GET" else None, csrf=False)
    assert r.status_code in (401, 403), f"{method} {path} sem sessão devolveu {r.status_code}"
    _assert_error_shape(r)


def _assert_error_shape(r):
    data = r.json()
    assert set(data) >= {"error", "message"}, f"erro fora do formato {{error, message}}: {data}"
    blob = json.dumps(data)
    for leak in ("Traceback", 'File "', "sqlalchemy", "psycopg", "/home/", "site-packages"):
        assert leak not in blob, f"erro vaza detalhe interno: {leak}"


def test_unknown_route_json_404(anon):
    r = anon.get("/definitely-not-a-route")
    assert r.status_code == 404
    _assert_error_shape(r)


def test_error_does_not_echo_raw_input(user):
    evil = "<script>alert(1)</script>"
    r = user.client.post("/vault/addresses", {"label": evil, "postal_code": evil})
    assert evil not in r.text, "API ecoou input sem escapar"


def test_discover_stream_contract(user):
    sid, res = flows.discover(user)
    assert "text/event-stream" in res.content_type
    assert not res.timed_out, "stream não terminou dentro do limite"
    assert res.events, "nenhum evento"
    schema.assert_valid_events(res.events)
    assert res.events[0]["type"] == "session" and res.events[0]["session_id"] == sid
    assert res.events[-1]["type"] in ("done", "error")
    ts = [e["ts"] for e in res.events]
    assert ts == sorted(ts), "ts fora de ordem"
    assert res.products, "nenhum produto (sandbox stores no ar?)"
    for p in res.products:
        assert len(p["title"]) <= 120
    assert not scan_obj(res.events, "SSE discover")


def test_select_reaches_approval_with_contract(buyer):
    sid, res = flows.discover(buyer)
    safe = flows.pick_safe_sandbox(res)
    assert safe, "nenhum produto de loja sandbox segura"
    sel = buyer.client.select(sid, safe["id"])
    schema.assert_valid_events(sel.events)
    ar = sel.first("approval_required")
    assert ar, f"sem approval_required: {[e['type'] for e in sel.events]}"
    it = ar["intent"]
    assert it["total_cents"] == it["subtotal_cents"] + it["shipping_cents"]
    assert it["address"]["ref"] in buyer.address_refs
    assert 0 < it["expires_in_s"] <= 900
    assert not scan_obj(sel.events, "SSE select")


def test_vault_summary_only_masks(user):
    r = user.client.get("/vault/summary")
    assert r.status_code == 200
    assert not scan_obj(r.json(), "/vault/summary")
    assert user.address_refs[0] in r.text


@pytest.mark.parametrize("path", ["/orders", "/audit", "/me"])
def test_reads_are_json_and_clean(user, path):
    r = user.client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert not scan_obj(r.json(), path)


def test_audit_chain_verifies(buyer):
    flows.discover(buyer)
    r = buyer.client.get("/audit")
    data = r.json()
    events = data.get("events", data) if isinstance(data, dict) else data
    assert isinstance(events, list) and events, "audit vazio após uma busca"
    prev = None
    for e in events:
        assert "hash" in e and "prev_hash" in e
        if prev is not None:
            assert e["prev_hash"] == prev, "cadeia de hash quebrada"
        prev = e["hash"]
