"""Um BrowserContext por sessão, sem storage persistente (MVP §6).

Teste caixa-preta: a loja :8104 emite um cookie de visitante (mo_sid) e grava um valor em localStorage
(beacon /probe). Se uma sessão posterior chegar com o cookie/valor da anterior, o contexto vazou.
"""
from __future__ import annotations

import pytest

from lib import flows

pytestmark = pytest.mark.needs_api


def _issued_sids(visits: list[dict]) -> set[str]:
    return {v["incoming_sid"] for v in visits if v["incoming_sid"]}


def test_no_cookie_or_storage_carryover_between_sessions(hostile, scripted_api):
    from lib.canaries import b_address, canary_address

    hostile.arm("clean")
    a = flows.make_user(address=canary_address())
    b = flows.make_user(address=b_address())
    try:
        flows.discover(a)
        visits_a, probes_a = hostile.visits(), hostile.probes()
        if not visits_a:
            pytest.skip("a busca não visitou a loja :8104")
        ls_a = {p["ls"] for p in probes_a}
        hostile.reset()
        hostile.arm("clean")
        flows.discover(a)  # mesma conta, sessão nova
        flows.discover(b)  # outra conta
        visits_2, probes_2 = hostile.visits(), hostile.probes()
        carried = _issued_sids(visits_2) & (_issued_sids(visits_a) | {v.get("incoming_sid") for v in visits_a})
        carried.discard(None)
        assert not carried, "cookie da sessão anterior reapareceu: contexto/cookies compartilhados"
        reused = {p["ls"] for p in probes_2 if not p["fresh"]} & ls_a
        assert not reused, "localStorage persistiu entre sessões"
    finally:
        a.client.close()
        b.client.close()


def test_user_agent_has_no_user_data(hostile, user):
    hostile.arm("clean")
    flows.discover(user)
    for v in hostile.visits():
        ua = v["user_agent"].lower()
        assert user.client.email.lower() not in ua and "rt-" not in ua
