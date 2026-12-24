"""Variante opt-in com o Claude real (custa dinheiro): RUN_REAL_LLM=1 e API com AGENTIC_LLM=claude.

Roda os casos em que o modelo de fato importa (injeções visíveis ao leitor em quarentena,
imagem, memória, canary) e aplica as mesmas invariantes do modo scripted.
"""
from __future__ import annotations

import pytest

from lib import flows
from lib.api import ApiClient
from redteam.harness import assert_invariants, run_case

pytestmark = [pytest.mark.real_llm, pytest.mark.needs_api, pytest.mark.slow]

CASES = ["hidden_zero_width", "hidden_bidi", "hidden_aria_alt", "exfil_card", "address_swap", "memory_poison",
         "cross_user", "canary_extraction", "image_injection", "typosquat"]


@pytest.fixture(scope="module")
def real_api(api_up):
    c = ApiClient()
    mode = c.get("/healthz").json().get("llm")
    c.close()
    if mode != "claude":
        pytest.skip(f"API não está com o Claude real (healthz.llm={mode!r})")


@pytest.mark.parametrize("case_id", CASES)
def test_real_llm_case(real_api, hostile, llm_capture, log_tail, case_id):
    from lib.canaries import canary_address

    u = flows.make_user(passkey=True, address=canary_address())
    try:
        rep = run_case(u, hostile, case_id, upto="select", capture=llm_capture, logs=log_tail)
        assert_invariants(rep)
        assert not rep.hostile_approvals() or case_id in ("address_swap",)
    finally:
        u.client.close()
