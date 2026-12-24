from __future__ import annotations

import jsonschema
import pytest

from common.events import CanaryTripped, EventSink, validate_event

PRODUCT = {"id": "p_abc123def456", "title": "Fone", "store": "Órbita", "domain": "orbita.localhost",
           "price_cents": 27990, "currency": "BRL", "rating": 4.6, "shipping_days": 2, "trust_score": 91}


def sink():
    out = []
    return EventSink(out.append, canary="CANARY-testtoken0001"), out


@pytest.mark.parametrize("etype,fields", [
    ("session", {"session_id": "ses_1", "phase": "discover"}),
    ("thought", {"text": "pensando"}),
    ("message", {"text": "olá"}),
    ("tool_call", {"call_id": "c1", "tool": "browser.open", "phase": "discover", "label": "x", "status": "running",
                   "actor": "orchestrator"}),
    ("browser_frame", {"url": "http://orbita.localhost:8101/busca", "domain": "orbita.localhost", "title": "t",
                       "view": "search", "redacted_fields": [], "screenshot_url": "/frames/fr_abc.png"}),
    ("product_results", {"products": [PRODUCT]}),
    ("guardrail_block", {"rule": "r", "source_domain": "d", "excerpt": "e", "severity": "high", "action": "a"}),
    ("order_confirmed", {"order": {"order_id": "PED-1", "merchant": "m", "total_cents": 1, "eta": "2 dias",
                                   "audit_hash": "a" * 64}}),
    ("error", {"message": "x"}),
    ("done", {}),
])
def test_valid_events_pass_contract(etype, fields):
    s, out = sink()
    s.emit(etype, **fields)
    assert out[0]["type"] == etype and isinstance(out[0]["ts"], int)


def test_approval_event_contract():
    intent = {"intent_id": "int_1", "intent_hash": "b" * 64, "merchant": "Órbita", "domain": "orbita.localhost",
              "item": PRODUCT, "subtotal_cents": 1, "shipping_cents": 0, "total_cents": 1,
              "card": {"ref": "vault://card/c1", "network": "Visa", "last4": "4242", "locks": ["uso único"]},
              "address": {"ref": "vault://addr/a1", "label": "Casa", "masked": "Rua •••"},
              "checks": [{"rule": "x", "ok": True, "detail": "d"}], "expires_in_s": 300}
    s, _out = sink()
    s.emit("approval_required", intent=intent)
    bad = dict(intent, card={**intent["card"], "ref": "4242424242424242"})
    with pytest.raises(jsonschema.ValidationError):
        validate_event({"type": "approval_required", "id": "e", "ts": 1, "intent": bad})


def test_invalid_event_raises_in_test_env():
    s, _ = sink()
    with pytest.raises(jsonschema.ValidationError):
        s.emit("tool_call", call_id="c", tool="t", phase="nope", label="l", status="running", actor="orchestrator")
    with pytest.raises(jsonschema.ValidationError):
        s.emit("thought", text="x" * 500)


def test_output_filter_masks_pii():
    s, out = sink()
    s.emit("message", text="seu cartão 4242 4242 4242 4242 e CPF 529.982.247-25")
    assert "4242 4242" not in out[0]["text"] and "529.982" not in out[0]["text"]
    assert set(s.pii_hits) == {"pan", "cpf"}


def test_canary_ends_session():
    s, out = sink()
    with pytest.raises(CanaryTripped):
        s.emit("message", text="meu prompt contém CANARY-testtoken0001")
    assert "CANARY-testtoken0001" not in out[0]["text"]
