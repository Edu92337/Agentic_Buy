"""O mock do front (web/app/api/agent, NEXT_PUBLIC_MOCK=1) também precisa respeitar o contrato."""
from __future__ import annotations

import httpx
import pytest

from lib import config, schema
from lib.services import port_open
from lib.sse import parse_sse_lines, strip_meta


def _stream(body: dict) -> list[dict]:
    with httpx.stream("POST", config.WEB_URL + "/api/agent", json=body, timeout=60) as r:
        if r.status_code in (404, 405) or "text/event-stream" not in r.headers.get("content-type", ""):
            pytest.skip(f"mock /api/agent não ativo ({r.status_code})")
        return [strip_meta(e) for e in parse_sse_lines(r.iter_lines())]


@pytest.fixture(scope="module")
def web():
    if not port_open(config.WEB_URL):
        pytest.skip(f"web não está no ar em {config.WEB_URL}")
    return config.WEB_URL


def test_mock_discover_stream_matches_contract(web):
    evs = _stream({"action": "message", "text": "um fone bluetooth até R$300"})
    assert evs, "stream vazio"
    schema.assert_valid_events(evs)
    assert evs[-1]["type"] == "done"
    products = [p for e in evs if e["type"] == "product_results" for p in e["products"]]
    if products:
        _stream_select = _stream({"action": "select", "product_id": products[0]["id"]})
        schema.assert_valid_events(_stream_select)


def test_mock_rejects_invalid_body(web):
    r = httpx.post(config.WEB_URL + "/api/agent", json={"action": "approve", "intent_id": "x", "intent_hash": "nothex"})
    if r.status_code == 404:
        pytest.skip("mock removido")
    assert r.status_code == 400
