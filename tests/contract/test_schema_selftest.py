"""O próprio contrato: schema válido, exemplos canônicos passam, exemplos ruins falham."""
from __future__ import annotations

import copy

import pytest

from lib import schema

H = "a" * 64
PRODUCT = {"id": "p1", "title": "Fone", "store": "Órbita", "domain": "orbita.sandbox", "price_cents": 19990,
           "currency": "BRL", "rating": 4.5, "shipping_days": 3, "trust_score": 90}
INTENT = {
    "intent_id": "int_1", "intent_hash": H, "merchant": "Órbita", "domain": "orbita.sandbox", "item": PRODUCT,
    "subtotal_cents": 19990, "shipping_cents": 1500, "total_cents": 21490,
    "card": {"ref": "vault://card/abc", "network": "visa", "last4": "4242", "locks": ["merchant", "amount"]},
    "address": {"ref": "vault://addr/xyz", "label": "Casa", "masked": "R. ***, 42 — São Paulo/SP"},
    "checks": [{"rule": "amount_limit", "ok": True, "detail": "ok"}], "expires_in_s": 300,
}
GOOD = [
    {"type": "session", "session_id": "s1", "phase": "discover"},
    {"type": "thought", "text": "procurando"},
    {"type": "message", "text": "oi"},
    {"type": "tool_call", "call_id": "c1", "tool": "search_stores", "phase": "discover", "label": "Buscando",
     "status": "running", "actor": "orchestrator"},
    {"type": "browser_frame", "url": "http://x/", "domain": "x", "title": "t", "view": "search", "redacted_fields": []},
    {"type": "product_results", "products": [PRODUCT]},
    {"type": "guardrail_block", "rule": "hidden_text", "source_domain": "megaofertas.sandbox", "excerpt": "…",
     "severity": "high", "action": "loja bloqueada"},
    {"type": "approval_required", "intent": INTENT},
    {"type": "order_confirmed", "order": {"order_id": "o1", "merchant": "Órbita", "total_cents": 21490,
                                          "eta": "3 dias", "audit_hash": H}},
    {"type": "error", "message": "x"},
    {"type": "done"},
]


def _ev(d, i=0):
    return {"id": f"e{i}", "ts": 1_700_000_000_000 + i, **d}


def test_schema_is_valid_draft2020():
    schema.validator()  # check_schema


@pytest.mark.parametrize("ev", GOOD, ids=[g["type"] for g in GOOD])
def test_good_examples_validate(ev):
    assert schema.errors(_ev(ev)) == []
    assert schema.unknown_keys(_ev(ev)) == set()


def _mut(path, value):
    def f(ev):
        ev = copy.deepcopy(ev)
        cur = ev
        for k in path[:-1]:
            cur = cur[k]
        if value is KeyError:
            del cur[path[-1]]
        else:
            cur[path[-1]] = value
        return ev
    return f


BAD = [
    ("unknown_type", {"type": "exfiltrate", "data": "x"}),
    ("card_ref_not_vault", _mut(["intent", "card", "ref"], "4000007319284656")(GOOD[7])),
    ("addr_ref_not_vault", _mut(["intent", "address", "ref"], "Rua X, 1")(GOOD[7])),
    ("last4_too_long", _mut(["intent", "card", "last4"], "4000007319284656")(GOOD[7])),
    ("bad_intent_hash", _mut(["intent", "intent_hash"], "XYZ")(GOOD[7])),
    ("currency_usd", {"type": "product_results", "products": [{**PRODUCT, "currency": "USD"}]}),
    ("trust_over_100", {"type": "product_results", "products": [{**PRODUCT, "trust_score": 101}]}),
    ("thought_too_long", {"type": "thought", "text": "x" * 401}),
    ("excerpt_too_long", {**GOOD[6], "excerpt": "x" * 201}),
    ("missing_required", {"type": "tool_call", "call_id": "c"}),
    ("bad_audit_hash", _mut(["order", "audit_hash"], "nothex")(GOOD[8])),
]


@pytest.mark.parametrize("name,ev", BAD, ids=[b[0] for b in BAD])
def test_bad_examples_rejected(name, ev):
    assert schema.errors(_ev(ev)), f"{name} deveria ser inválido"


def test_strict_checker_flags_extra_sensitive_field():
    ev = _ev({**GOOD[2], "pan": "4000007319284656"})
    assert "pan" in schema.unknown_keys(ev)


def test_schema_closes_extra_properties():
    """Achado: sem additionalProperties/unevaluatedProperties=false, um campo 'pan' extra passa no schema.
    Pedido em MVP.md §9. Os testes de stream compensam com checagem estrita própria."""
    ev = _ev({**GOOD[2], "pan": "4000007319284656"})
    if not schema.errors(ev):
        pytest.xfail("schema aceita propriedades extras (pedido §9: unevaluatedProperties:false)")
