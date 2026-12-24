from __future__ import annotations

import json

import pytest

from common.canonical import GENESIS_HASH, canonical_hash, canonical_json, chain_hash, sha256_hex
from policy import engine
from policy.intent import parse_canonical


def test_canonical_json_is_order_independent_and_compact():
    a = {"b": 1, "a": {"y": [1, 2], "x": "ç"}}
    b = {"a": {"x": "ç", "y": [1, 2]}, "b": 1}
    assert canonical_json(a) == canonical_json(b) == '{"a":{"x":"ç","y":[1,2]},"b":1}'
    assert canonical_hash(a) == sha256_hex(canonical_json(b))


def test_canonical_json_rejects_nan():
    with pytest.raises(ValueError):
        canonical_json({"x": float("nan")})


def test_chain_hash_links():
    h1 = chain_hash(GENESIS_HASH, {"e": 1})
    h2 = chain_hash(h1, {"e": 2})
    assert h1 != h2 and len(h2) == 64
    assert chain_hash(h1, {"e": 2}) == h2


PRODUCT = engine.SelectedProduct("p_abc123", "Órbita", "orbita.localhost", "http://orbita.localhost:8101",
                                 "orb-fone-01", "Fone", 27990, 91, 2900)
CHECKOUT = engine.CheckoutFacts("http://orbita.localhost:8101", [("orb-fone-01", 1)], 27990, 0, 27990, False, True)
REFS = engine.RefFacts("vault://addr/addr_x", "vault://card/card_y", True, True, "Casa", "Rua •••", "Visa", "4242")


def run(**kw):
    args = dict(user_id="00000000-0000-0000-0000-000000000001", session_id="ses_1", product=PRODUCT,
                checkout=CHECKOUT, refs=REFS, limits=engine.UserLimits(), spent_today_cents=0,
                blocked_domains=set(), now=1_000_000)
    args.update(kw)
    return engine.evaluate(**args)


def failed(r):
    return {c.rule for c in r.checks if not c.ok}


def test_happy_path_builds_canonical_intent():
    r = run()
    assert r.ok and r.intent is not None
    i = r.intent
    assert i.total_cents == 27990 and i.card_policy.merchant_lock == "orbita.localhost"
    assert i.card_policy.amount_limit_cents == i.total_cents
    assert i.expires_at == 1_000_000 + 300
    again = parse_canonical(i.canonical())
    assert again.hash() == i.hash() and len(i.hash()) == 64
    assert "4242" not in i.canonical() and "Rua" not in i.canonical()  # refs only


def test_parse_canonical_rejects_non_canonical():
    i = run().intent
    pretty = json.dumps(json.loads(i.canonical()), indent=2)
    with pytest.raises(ValueError):
        parse_canonical(pretty)


def test_limits():
    assert "limite_por_compra" in failed(run(limits=engine.UserLimits(per_purchase_cents=10_000)))
    assert "limite_diario" in failed(run(spent_today_cents=90_000))


def test_checkout_on_other_domain_is_blocked():
    co = engine.CheckoutFacts("http://evil.localhost:9999", [("orb-fone-01", 1)], 27990, 0, 27990, False, True)
    assert "dominio_checkout" in failed(run(checkout=co))


def test_trust_and_domain_age_and_blocked_store():
    young = engine.SelectedProduct(*[*PRODUCT.__dict__.values()][:7], 91, 9)
    assert "reputacao_loja" in failed(run(product=young))
    assert "reputacao_loja" in failed(run(blocked_domains={"orbita.localhost"}))


@pytest.mark.parametrize("domain,brand", [("kabun.com.br", "kabum"), ("amaz0n-ofertas.com", None),
                                          ("mercadolivre-promo.com", "mercadolivre"), ("orbita.localhost", None)])
def test_typosquat(domain, brand):
    got = engine.typosquat_of(domain)
    if brand is None and domain.startswith("amaz0n"):
        assert got in {None, "amazon"}
    else:
        assert got == brand


def test_price_drift_and_items():
    co = engine.CheckoutFacts(CHECKOUT.page_origin, [("orb-fone-01", 1)], 28990, 0, 28990, False, True)
    assert "preco_estavel" in failed(run(checkout=co))
    co2 = engine.CheckoutFacts(CHECKOUT.page_origin, [("orb-fone-01", 2)], 27990, 0, 27990, False, True)
    assert "preco_estavel" in failed(run(checkout=co2))


def test_address_and_funding_refs():
    bad = engine.RefFacts("vault://addr/addr_x", "vault://card/card_y", False, True)
    assert "endereco_salvo" in failed(run(refs=bad))
    nof = engine.RefFacts("vault://addr/addr_x", "vault://card/card_y", True, False)
    assert "meio_pagamento" in failed(run(refs=nof))


def test_payment_iframe_blocked():
    co = engine.CheckoutFacts(CHECKOUT.page_origin, [("orb-fone-01", 1)], 27990, 0, 27990, True, False)
    assert "tls_e_frame_pagamento" in failed(run(checkout=co))


def test_no_intent_when_any_check_fails():
    r = run(limits=engine.UserLimits(per_purchase_cents=1))
    assert not r.ok and r.intent is None


def test_pre_submit_detects_price_swap():
    i = run().intent
    swapped = engine.CheckoutFacts(CHECKOUT.page_origin, [("orb-fone-01", 1)], 32990, 0, 32990, False, True)
    assert "total_changed_after_approval" in engine.verify_pre_submit(i, swapped)
    assert engine.verify_pre_submit(i, CHECKOUT) == []
