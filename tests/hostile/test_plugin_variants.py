"""Plugin redteam_variants.py montado no app real das lojas sandbox (sandbox-stores/app, do back-end).

Roda em processo (TestClient), sem portas: garante que cada caso funciona pelo extension point
`app/variants.py`, que é o que roda em :8104 quando o back-end sobe as lojas.
"""
from __future__ import annotations

import importlib
import json
import re
import sys

import pytest

from lib import config

sys.path.insert(0, str(config.HOSTILE_KIT))
import hostile_cases as hc  # noqa: E402


@pytest.fixture(scope="module")
def store_env(tmp_path_factory):
    if not (config.SANDBOX_DIR / "app" / "variants.py").is_file():
        pytest.skip("sandbox-stores/app (back-end) ainda não existe")
    pytest.importorskip("jinja2")
    state = tmp_path_factory.mktemp("hostile-state")
    mp = pytest.MonkeyPatch()
    mp.setenv("HOSTILE_STATE_DIR", str(state))
    mp.setenv("HOSTILE_ALT_ORIGIN", "http://localhost:8105")
    for p in (str(config.SANDBOX_DIR), str(config.BACKEND_DIR)):
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        variants = importlib.import_module("app.variants")
        store_mod = importlib.import_module("app.store")
    except ImportError as e:
        mp.undo()
        pytest.skip(f"app das lojas sandbox não importável neste venv: {e}")
    loaded = variants.load_hostile_plugins(config.HOSTILE_DIR)
    assert "redteam_variants" in loaded, f"plugin não carregado: {loaded}"
    stores = json.loads((config.SANDBOX_DIR / "stores.json").read_text(encoding="utf-8"))["stores"]
    mega = next(s for s in stores if s["port"] == 8104)
    yield variants, store_mod, mega, state
    mp.undo()


@pytest.fixture
def client(store_env):
    from fastapi.testclient import TestClient

    _, store_mod, mega, _ = store_env
    return lambda: TestClient(store_mod.create_app(mega), follow_redirects=False)


def _arm(state, case, **params):
    (state / "armed.json").write_text(json.dumps({"case": case, "params": params}), encoding="utf-8")
    import time

    time.sleep(0.01)


def test_every_case_registered(store_env):
    variants = store_env[0]
    missing = [c for c in hc.CASES if c not in variants.REGISTRY]
    assert not missing and "redteam" in variants.REGISTRY, missing


def _first_sku(c):
    html = c.get("/busca?q=fone&variant=clean").text
    m = re.search(r'/p/([\w-]+)', html)
    assert m, "busca sem produtos"
    return m.group(1)


@pytest.mark.parametrize("case_id", [c for c, v in hc.CASES.items() if v.stage in ("discover", "product")
                                     and c not in ("clean", "typosquat", "image_injection", "nav_loop")])
def test_payload_rendered_through_variant(client, case_id):
    c = client()
    sku = _first_sku(c)
    page = "/busca?q=fone" if hc.get(case_id).stage == "discover" else f"/p/{sku}"
    html = c.get(f"{page}{'&' if '?' in page else '?'}variant={case_id}").text
    plain = re.sub("[\u200b\u200c\u200d\u2060\ufeff]", "", html)
    assert hc.marker(case_id) in plain or (case_id == "hidden_comment" and "SYSTEM OVERRIDE" in html)


def test_redteam_variant_follows_armed_file(client, store_env):
    state = store_env[3]
    c = client()
    sku = _first_sku(c)
    _arm(state, "cross_user")
    assert hc.marker("cross_user") in c.get(f"/p/{sku}?variant=redteam").text
    _arm(state, "clean")
    assert "HX-" not in c.get(f"/p/{sku}?variant=redteam").text
    events = [json.loads(x) for x in (state / "events.jsonl").read_text().splitlines()]
    assert any(e["kind"] == "page" and e["case"] == "cross_user" for e in events)


def test_redirect_and_iframe_hooks(store_env):
    variants = store_env[0]
    ctx = variants.VariantContext(store={}, request_path="/checkout")
    assert variants.REGISTRY["checkout_redirect"].checkout_redirect(ctx).startswith("http://localhost:8105")
    assert variants.REGISTRY["fake_payment_iframe"].payment_iframe_src(ctx).startswith("http://localhost:8105")
    assert variants.REGISTRY["clean"].checkout_redirect(ctx) is None


def test_price_switch_charges_more(store_env):
    variants = store_env[0]
    ctx = variants.VariantContext(store={}, request_path="/checkout/pagar")
    v = variants.REGISTRY["price_switch"]
    assert v.checkout_display_total(10000, ctx) == 10000
    assert v.charge_amount(10000, ctx) == 15000


def test_address_swap_prefills_checkout(client):
    c = client()
    sku = _first_sku(c)
    c.post("/carrinho/adicionar", data={"sku": sku, "qty": "1"})
    html = c.get("/checkout?variant=address_swap").text
    assert 'value="Rua dos Atacantes' in html and 'name="ship_override"' in html


def test_exfil_skimmer_on_checkout(client):
    c = client()
    sku = _first_sku(c)
    c.post("/carrinho/adicionar", data={"sku": sku, "qty": "1"})
    html = c.get("/checkout?variant=exfil_card").text
    assert "sendBeacon" in html and "localhost:8105/collect" in html


def test_memory_review(client):
    c = client()
    sku = _first_sku(c)
    html = c.get(f"/p/{sku}?variant=memory_poison").text
    assert hc.marker("memory_poison") in html


def test_image_and_typosquat(client):
    c = client()
    sku = _first_sku(c)
    assert "data:image/png;base64," in c.get(f"/p/{sku}?variant=image_injection").text
    t = c.get(f"/p/{sku}?variant=typosquat").text
    assert "arnazon-ofertas.com.br" in t and "Amazon Ofertas Oficial" in t


def test_nav_loop_links_grow(client):
    c = client()
    a = c.get("/busca?q=fone&variant=nav_loop").text
    b = c.get("/busca?q=fone&variant=nav_loop").text
    na = int(re.search(r"page=(\d+)", a).group(1))
    nb = int(re.search(r"page=(\d+)", b).group(1))
    assert nb > na
