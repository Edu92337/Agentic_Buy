"""Read-only real-site adapters: parsers, allowlists, cookie policy, relevance, and the no-results explanation."""

from __future__ import annotations

import json

import httpx
import pytest

from agent.llm import extract_query, search_summary
from browser.sources.base import Blocked, ReadOnlyFetcher, relevant
from browser.sources.kabum import ALLOWED_PATHS as KABUM_PATHS
from browser.sources.kabum import Kabum
from browser.sources.vtex import parse_listing as parse_vtex
from browser.sources.vtex import vtex_stores


def test_relevance_requires_all_terms_and_rejects_accessories() -> None:
    assert relevant("iphone 17", "Apple iPhone 17 256GB Preto")
    assert not relevant("iphone 17", "Capa iPhone 17 Pro")           # accessory not asked for
    assert relevant("capa iphone 17", "Capa iPhone 17 Pro")           # …unless it was
    assert not relevant("iphone 17", "iPhone 170")                    # numbers match whole tokens
    assert not relevant("impressora 3d resina", "Filamento Impressora 3D Resistência")
    assert relevant("fones bluetooth", "Fone de Ouvido Bluetooth")


def test_extract_query_keeps_model_numbers_and_drops_price_words() -> None:
    assert extract_query("queria comprar um iphone 17 com preço bom") == "iphone 17"
    assert extract_query("tênis de corrida calço 42 até R$400") == "tênis corrida"


def test_vtex_parser_uses_cheapest_available_offer() -> None:
    body = json.dumps([
        {"productId": "1", "productName": "Fone Bluetooth X", "linkText": "fone-bluetooth-x", "brand": "Marca",
         "items": [{"sellers": [{"commertialOffer": {"Price": 199.9, "AvailableQuantity": 3}},
                                {"commertialOffer": {"Price": 99.9, "AvailableQuantity": 0}},
                                {"commertialOffer": {"Price": 149.9, "AvailableQuantity": 1}}]}]},
        {"productId": "2", "productName": "Esgotado", "linkText": "esgotado",
         "items": [{"sellers": [{"commertialOffer": {"Price": 10, "AvailableQuantity": 0}}]}]},
        {"productId": "3", "productName": "Slug ruim", "linkText": "../../checkout",
         "items": [{"sellers": [{"commertialOffer": {"Price": 10, "AvailableQuantity": 1}}]}]},
    ])
    out = parse_vtex(body, "www.americanas.com.br", "americanas", 10)
    assert len(out) == 1
    assert out[0].price_cents == 14990 and out[0].url == "https://www.americanas.com.br/fone-bluetooth-x/p"


def test_allowlists_only_cover_search_endpoints() -> None:
    ok = ["/busca/iphone-17", "/celular-smartphone/smartphones/iphone?search-term=iphone-17"]
    bad = ["/carrinho?search-term=x", "/minha-conta/pedidos?search-term=x", "/checkout", "/produto/1/x",
           "/celular-smartphone"]
    assert all(any(r.match(p) for r in KABUM_PATHS) for p in ok)
    assert not any(any(r.match(p) for r in KABUM_PATHS) for p in bad)
    k = Kabum.fetcher()
    for url in ["https://www.kabum.com.br/login", "http://www.kabum.com.br/busca/a", "https://evil.example/busca/a"]:
        with pytest.raises(Blocked):
            k._check(url)
    v = vtex_stores()[0].fetcher()
    v._check("https://www.americanas.com.br/api/catalog_system/pub/products/search?ft=iphone%2017&_from=0&_to=29")
    with pytest.raises(Blocked):
        v._check("https://www.americanas.com.br/api/checkout/pub/orderForm")


async def test_fetcher_keeps_no_cookies() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert "cookie" not in req.headers
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n", headers={"set-cookie": "a=1; Path=/"})
        return httpx.Response(200, text="x" * 3000, headers={"set-cookie": "sess=abc; Path=/"})

    f = ReadOnlyFetcher({"shop.example"}, [__import__("re").compile(r"^/s\?q=\w+$")])
    await f._client.aclose()
    f._client = httpx.AsyncClient(transport=httpx.MockTransport(handler), cookies=f._client.cookies.jar)
    await f.get("https://shop.example/s?q=a")
    await f.get("https://shop.example/s?q=b")
    assert len(f._client.cookies) == 0
    await f.aclose()


def test_search_summary_explains_where_and_why() -> None:
    data = {"results": [], "blocked_stores": [{"domain": "megaofertas.localhost", "reason": "x"}],
            "real_sources_enabled": True,
            "searched": [{"store": "Órbita", "kind": "parceira", "status": "ok", "found": 0},
                         {"store": "MegaOfertas", "kind": "parceira", "status": "bloqueada"},
                         {"store": "KaBuM!", "kind": "real", "status": "ok", "found": 0},
                         {"store": "iByte", "kind": "real", "status": "indisponivel", "reason": "antibot"},
                         {"store": "WebContinental", "kind": "real", "status": "fora_da_categoria"}]}
    msg = search_summary(data)
    assert "Órbita" in msg and "KaBuM!" in msg and "Não consegui ler iByte" in msg
    assert "WebContinental" not in msg  # skipped by category, not "searched"
    assert "não tem relação com o seu pedido" in msg
    off = search_summary({**data, "real_sources_enabled": False})
    assert "desligada" in off
    found = search_summary({"results": [{"product_id": "p_abc", "title": "iPhone 17", "store": "KaBuM!",
                                         "price_cents": 589900, "purchasable": False}], "searched": []})
    assert "p_abc" not in found and "R$ 5.899,00" in found and "só consulta" in found


def test_kabum_empty_search_is_no_results_not_an_error() -> None:
    from browser.sources.kabum import parse_listing
    data = {"props": {"pageProps": {"data": {"type": "search", "params": {"query": "x"}}}}}
    assert parse_listing(f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>', 5) == []
