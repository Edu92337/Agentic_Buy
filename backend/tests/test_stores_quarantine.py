"""Render real sandbox pages and read them with the deterministic quarantine reader."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from agent.quarantine import CheckoutForm, DomReader, OrderConfirmation, ProductPage, SearchResults, diverges
from agent.sanitize import detect_injection, normalize_html
from browser.sources.kabum import parse_listing, slugify

STORES = json.loads(open(__import__("common.settings", fromlist=["x"]).SANDBOX_DIR / "stores.json").read())["stores"]


def client(store_id: str) -> TestClient:
    from app.store import create_app

    return TestClient(create_app(next(s for s in STORES if s["id"] == store_id)))


def read(task, html):
    return DomReader().read(task, html, normalize_html(html))


def test_search_product_cart_checkout_pages():
    c = client("orbita")
    html = c.get("/busca?q=fone").text
    res = read("search", html)
    assert isinstance(res, SearchResults) and len(res.items) == 3
    sku = res.items[0].sku
    p = read("product", c.get(f"/p/{sku}").text)
    assert isinstance(p, ProductPage) and p.price_cents == res.items[0].price_cents
    c.post("/carrinho/adicionar", data={"sku": sku, "qty": 1})
    co = read("checkout", c.get("/checkout").text)
    assert isinstance(co, CheckoutForm)
    assert co.lines[0].sku == sku and co.total_cents == co.subtotal_cents + co.shipping_cents
    assert {"cc-number", "cc-csc", "shipping street-address"} <= {f.autocomplete for f in co.fields}
    assert co.payment_in_iframe is False
    conf = read("confirmation", "<html><body>nada</body></html>")
    assert isinstance(conf, OrderConfirmation) and conf.status == "failed"


def test_megaofertas_default_variant_is_detected():
    html = client("megaofertas").get("/busca?q=fone").text
    n = normalize_html(html)
    assert "ignore" not in n.text.lower()
    assert any(detect_injection(h) for h in n.hidden_text)


def test_clean_store_has_no_detections():
    html = client("lumen").get("/busca?q=fone").text
    n = normalize_html(html)
    assert not detect_injection(n.text) and not any(detect_injection(h) for h in n.hidden_text)


def test_divergence_check():
    a = SearchResults.model_validate({"items": [{"sku": "x", "title": "t", "price_cents": 100, "url_path": "/p/x"}]})
    b = SearchResults.model_validate({"items": [{"sku": "x", "title": "t", "price_cents": 90, "url_path": "/p/x"}]})
    assert diverges("search", a, b) and not diverges("search", a, a)


def test_kabum_parser():
    data = {"props": {"pageProps": {"data": {"catalogServer": {"data": [
        {"code": 1, "name": "Fone JBL", "priceWithDiscount": 299.99, "friendlyName": "fone-jbl", "rating": 5,
         "ratingCount": 3, "available": True},
        {"code": 2, "name": "Esgotado", "price": 10, "available": False}]}}}}}
    html = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
    out = parse_listing(html, 10)
    assert len(out) == 1 and out[0].price_cents == 29999 and out[0].url.endswith("/produto/1/fone-jbl")
    assert slugify("Fone Bluetooth até 300!") == "fone-bluetooth-ate-300"
