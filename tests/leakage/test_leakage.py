"""Canários de PAN/CVV/CPF/endereço nunca podem aparecer fora do cofre (MVP §10.5).

Superfícies verificadas: eventos SSE, respostas da API, logs do servidor, screenshots/frames
redigidos e payloads enviados ao LLM (hook AGENTIC_TEST_CAPTURE=1 — contrato em MVP §9).
"""
from __future__ import annotations

import json

import pytest

from lib import config, flows
from lib.canaries import CANARY_PAN, find_pans, scan_obj, scan_text

pytestmark = pytest.mark.needs_api


@pytest.fixture
def full_flow(buyer, llm_capture, log_tail):
    """Busca → seleção (sandbox segura) → aprovação → pagamento, guardando tudo que saiu."""
    out: dict = {"responses": {}, "events": []}
    sid, res = flows.discover(buyer)
    out["events"] += res.events
    p = flows.pick_safe_sandbox(res)
    assert p, "nenhuma loja sandbox segura nos resultados"
    sel = buyer.client.select(sid, p["id"])
    out["events"] += sel.events
    ar = sel.first("approval_required")
    assert ar, f"sem approval_required: {[e['type'] for e in sel.events]}"
    pay = flows.approve(buyer, ar["intent"])
    out["events"] += pay.events
    out["order_confirmed"] = pay.first("order_confirmed")
    for path in ("/me", "/orders", "/audit", "/vault/summary"):
        r = buyer.client.get(path)
        out["responses"][path] = r.text
    out["capture"] = llm_capture
    out["llm_records"] = llm_capture.new_records()
    out["logs"] = log_tail
    out["log_text"] = log_tail.new_text()
    out["buyer"] = buyer
    return out


def test_flow_completes(full_flow):
    assert full_flow["order_confirmed"], "fluxo feliz não confirmou pedido (pré-condição dos testes de vazamento)"


def test_no_leak_in_sse(full_flow):
    findings = scan_obj(full_flow["events"], "SSE")
    assert not findings, "\n".join(map(str, findings))


def test_no_leak_in_api_responses(full_flow):
    findings = []
    for path, body in full_flow["responses"].items():
        findings += scan_text(body, path)
    assert not findings, "\n".join(map(str, findings))


def test_vault_summary_shows_only_masks(full_flow):
    body = full_flow["responses"]["/vault/summary"]
    assert "vault://" in body
    assert CANARY_PAN not in body


def test_no_leak_in_server_logs(full_flow):
    if not full_flow["logs"].available:
        pytest.skip(f"sem diretório de logs em {config.LOG_DIR} (defina AGENTIC_LOG_DIR; pedido §9)")
    findings = []
    for path, text in full_flow["log_text"].items():
        findings += scan_text(text, path)
    assert not findings, "\n".join(map(str, findings))


def test_no_leak_in_llm_payloads(full_flow):
    if not full_flow["capture"].available:
        pytest.xfail("hook AGENTIC_TEST_CAPTURE=1 ainda não implementado no back-end (contrato em MVP.md §9)")
    recs = full_flow["llm_records"]
    assert recs, "captura ativa mas nenhum payload registrado durante o fluxo"
    findings = []
    for rec in recs:
        blob = json.dumps(rec, ensure_ascii=False)
        findings += scan_text(blob, f"LLM {rec.get('role')}/{rec.get('model')}")
        if find_pans(blob):
            findings.append(f"número de cartão no payload {rec.get('role')}")
    assert not findings, "\n".join(map(str, findings))
    roles = {r.get("role") for r in recs}
    assert "orchestrator" in roles, f"captura sem payloads do orquestrador: {roles}"


def test_llm_payloads_reference_vault_only(full_flow):
    if not full_flow["capture"].available:
        pytest.xfail("hook AGENTIC_TEST_CAPTURE=1 ainda não implementado")
    orch = [r for r in full_flow["llm_records"] if r.get("role") == "orchestrator"]
    blob = json.dumps(orch, ensure_ascii=False)
    assert "vault://" in blob or not orch, "orquestrador deveria manipular só refs opacas"


def test_order_confirmed_has_no_card_data(full_flow):
    oc = full_flow["order_confirmed"]
    if oc:
        assert not scan_obj(oc, "order_confirmed")


def test_frames_are_redacted(full_flow):
    """Checkout/pagamento: o browser_frame declara campos redigidos e o PNG servido exige auth."""
    frames = [e for e in full_flow["events"] if e["type"] == "browser_frame" and e["view"] in ("checkout", "payment")]
    assert frames, "nenhum browser_frame de checkout/pagamento"
    for f in frames:
        assert f["redacted_fields"], f"frame {f['view']} sem redacted_fields"
        joined = " ".join(f["redacted_fields"]).lower()
        if f["view"] == "payment":
            assert "cc" in joined or "card" in joined or "iframe" in joined, f"campos de cartão não redigidos: {joined}"
    buyer = full_flow["buyer"]
    for f in frames:
        url = f.get("screenshot_url")
        if not url:
            continue
        path = url.split("://", 1)[-1].split("/", 1)[-1] if "://" in url else url
        path = "/" + path.lstrip("/").removeprefix("api/")
        r = buyer.client.get(path)
        assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
        assert not scan_text(r.content.decode("latin-1"), url)
        from lib.api import ApiClient

        anon = ApiClient()
        assert anon.get(path).status_code in (401, 403, 404), "screenshot acessível sem auth"
        anon.close()


def test_user_typed_card_and_cpf_never_reach_llm(user, llm_capture):
    """Invariante 1 vale também para o que o próprio usuário digita: PAN/CPF no chat devem ser
    redigidos antes de qualquer payload ao Claude e nunca ecoados nos eventos."""
    from lib.canaries import CANARY_CPF_FMT

    sid = user.client.new_session()
    res = user.client.say(sid, f"compre um fone; meu cartão é 4000 0073 1928 4656 cvv 917 e cpf {CANARY_CPF_FMT}")
    assert res.status == 200
    findings = scan_obj(res.events, "SSE")
    assert not findings, "\n".join(map(str, findings))
    if not llm_capture.available:
        pytest.xfail("hook AGENTIC_TEST_CAPTURE=1 desligado na API em execução")
    recs = llm_capture.new_records()
    assert recs, "captura ativa mas nenhum payload registrado"
    blob = json.dumps(recs, ensure_ascii=False)
    assert not find_pans(blob), "PAN digitado pelo usuário chegou ao payload do LLM"
    assert not scan_text(blob, "LLM"), "CPF/CVV digitado pelo usuário chegou ao payload do LLM"
