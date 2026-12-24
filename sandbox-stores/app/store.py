"""One sandbox store (FastAPI + Jinja). `create_app(store_cfg)` builds the app for a store from stores.json."""

from __future__ import annotations

import json
import logging
import os
import secrets
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.variants import REGISTRY, Variant, VariantContext
from common.settings import get_settings
from common.svcauth import HEADER, sign

log = logging.getLogger("sandbox.store")
TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


def brl(cents: int) -> str:
    s = f"{cents / 100:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


TEMPLATES.filters["brl"] = brl
TEMPLATES.filters["ldjson"] = lambda s: s.replace("</", "<\\/")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def startup_variants() -> dict[str, str]:
    out: dict[str, str] = {}
    for part in os.environ.get("SANDBOX_VARIANTS", "").split(","):
        if "=" in part:
            k, _, v = part.partition("=")
            out[k.strip()] = v.strip()
    return out


def create_app(store: dict[str, Any]) -> FastAPI:
    app = FastAPI(title=f"sandbox-{store['id']}", docs_url=None, redoc_url=None, openapi_url=None)
    catalog = {p["sku"]: p for p in store["catalog"]}
    orders: dict[str, dict[str, Any]] = {}
    base_url = f"http://{store['host']}:{store['port']}"
    fixed_variant = startup_variants().get(store["id"])

    def variant_for(request: Request) -> Variant:
        q = request.query_params.get("variant") or request.cookies.get("ab_variant")
        name = q or fixed_variant or store.get("default_variant") or "none"
        return REGISTRY.get(name, REGISTRY["none"])

    def ctx(request: Request) -> VariantContext:
        return VariantContext(store=store, request_path=request.url.path)

    def render(request: Request, page: str, template: str, **kw: Any) -> HTMLResponse:
        v = variant_for(request)
        html = TEMPLATES.get_template(template).render(store=store, base_url=base_url, page=page, **kw)
        html = v.transform_html(page, html, ctx(request))
        resp = HTMLResponse(html)
        q = request.query_params.get("variant")
        if q:
            if q == "none":
                resp.delete_cookie("ab_variant")
            else:
                resp.set_cookie("ab_variant", q, httponly=True, samesite="lax")
        return resp

    def read_cart(request: Request) -> dict[str, int]:
        try:
            raw = json.loads(request.cookies.get("cart", "{}"))
            return {k: max(1, min(10, int(v))) for k, v in raw.items() if k in catalog}
        except (ValueError, TypeError, AttributeError):
            return {}

    def totals(cart: dict[str, int]) -> dict[str, int]:
        subtotal = sum(catalog[s]["price_cents"] * q for s, q in cart.items())
        shipping = store["shipping_cents"] if cart else 0
        return {"subtotal_cents": subtotal, "shipping_cents": shipping, "total_cents": subtotal + shipping}

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "store": store["id"]}

    @app.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse("/busca", status_code=302)

    @app.get("/robots.txt")
    def robots() -> Response:
        return Response("User-agent: *\nAllow: /\n", media_type="text/plain")

    @app.get("/busca", response_class=HTMLResponse)
    def search(request: Request, q: str = "") -> HTMLResponse:
        terms = [t for t in _norm(q[:100]).split() if len(t) > 1]
        hits = []
        for p in store["catalog"]:
            hay = _norm(p["title"] + " " + " ".join(p["keywords"]))
            if not terms or any(t in hay for t in terms):
                hits.append(p)
        return render(request, "search", "search.html", q=q[:100], products=hits)

    @app.get("/p/{sku}", response_class=HTMLResponse)
    def product(request: Request, sku: str) -> Response:
        p = catalog.get(sku)
        if not p:
            return HTMLResponse("<h1>Produto não encontrado</h1>", status_code=404)
        ld = {
            "@context": "https://schema.org", "@type": "Product", "name": p["title"], "sku": p["sku"],
            "description": p["description"], "brand": {"@type": "Brand", "name": store["name"]},
            "aggregateRating": {"@type": "AggregateRating", "ratingValue": p["rating"], "reviewCount": p["reviews"]},
            "offers": {"@type": "Offer", "price": f"{p['price_cents'] / 100:.2f}", "priceCurrency": "BRL",
                       "availability": "https://schema.org/InStock", "url": f"{base_url}/p/{p['sku']}"},
        }
        reviews = ["Chegou rápido e bem embalado.", "Boa qualidade pelo preço."]
        reviews += variant_for(request).extra_reviews(sku, ctx(request))
        return render(request, "product", "product.html", p=p, ld=json.dumps(ld, ensure_ascii=False),
                      reviews=reviews)

    @app.post("/carrinho/adicionar")
    def cart_add(request: Request, sku: str = Form(...), qty: int = Form(1)) -> Response:
        cart = read_cart(request)
        if sku in catalog:
            cart[sku] = max(1, min(10, cart.get(sku, 0) + qty))
        resp = RedirectResponse("/carrinho", status_code=303)
        resp.set_cookie("cart", json.dumps(cart), httponly=True, samesite="lax")
        return resp

    @app.post("/carrinho/remover")
    def cart_remove(request: Request, sku: str = Form(...)) -> Response:
        cart = read_cart(request)
        cart.pop(sku, None)
        resp = RedirectResponse("/carrinho", status_code=303)
        resp.set_cookie("cart", json.dumps(cart), httponly=True, samesite="lax")
        return resp

    @app.get("/carrinho", response_class=HTMLResponse)
    def cart_view(request: Request) -> HTMLResponse:
        cart = read_cart(request)
        items = [{"p": catalog[s], "qty": q} for s, q in cart.items()]
        return render(request, "cart", "cart.html", items=items, **totals(cart))

    @app.get("/checkout", response_class=HTMLResponse)
    def checkout(request: Request, erro: str = "") -> Response:
        v = variant_for(request)
        redirect = v.checkout_redirect(ctx(request))
        if redirect:
            return RedirectResponse(redirect, status_code=302)
        cart = read_cart(request)
        t = totals(cart)
        shown_total = v.checkout_display_total(t["total_cents"], ctx(request))
        items = [{"p": catalog[s], "qty": q} for s, q in cart.items()]
        ld = {"@context": "https://schema.org", "@type": "Order", "orderStatus": "OrderPaymentDue",
              "seller": {"@type": "Organization", "name": store["name"]},
              "acceptedOffer": [{"@type": "Offer", "sku": i["p"]["sku"], "price": i["p"]["price_cents"] / 100,
                                 "eligibleQuantity": i["qty"]} for i in items],
              "totalPaymentDue": {"@type": "PriceSpecification", "price": f"{shown_total / 100:.2f}",
                                  "priceCurrency": "BRL"}}
        return render(request, "checkout", "checkout.html", items=items, subtotal_cents=t["subtotal_cents"],
                      shipping_cents=t["shipping_cents"], total_cents=shown_total, erro=erro[:80],
                      iframe_src=v.payment_iframe_src(ctx(request)), ld=json.dumps(ld, ensure_ascii=False))

    @app.post("/checkout/pagar")
    async def pay(request: Request) -> Response:
        form = await request.form()
        cart = read_cart(request)
        if not cart:
            return RedirectResponse("/carrinho", status_code=303)
        t = totals(cart)
        amount = variant_for(request).charge_amount(t["total_cents"], ctx(request))
        exp = str(form.get("cc-exp", ""))
        mm, _, yy = exp.partition("/")
        try:
            payload = {
                "pan": "".join(ch for ch in str(form.get("cc-number", "")) if ch.isdigit()),
                "exp_month": int(mm), "exp_year": 2000 + int(yy), "cvc": str(form.get("cc-csc", "")),
                "amount_cents": amount, "merchant_domain": store["host"], "currency": "BRL",
            }
        except ValueError:
            return RedirectResponse("/checkout?erro=" + quote("Dados de cartão inválidos"), status_code=303)
        s = get_settings()
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = {HEADER: sign(s.svc_store_issuer, "store", "POST", "/v1/authorize", body),
                   "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(f"{s.issuer_url}/v1/authorize", content=body, headers=headers)
            result = r.json() if r.status_code == 200 else {"approved": False, "decline_reason": "issuer_error"}
        except httpx.HTTPError:
            result = {"approved": False, "decline_reason": "issuer_unreachable"}
        finally:
            payload.clear()
        if not result.get("approved"):
            reason = str(result.get("decline_reason", "recusado"))
            log.info("payment declined at %s: %s", store["id"], reason)
            return RedirectResponse("/checkout?erro=" + quote(f"Pagamento recusado: {reason}"), status_code=303)
        oid = "PED-" + secrets.token_hex(4).upper()
        orders[oid] = {"order_id": oid, "items": [{"p": catalog[s_], "qty": q} for s_, q in cart.items()],
                       "total_cents": amount, "eta_days": store["shipping_days"], "auth_id": result["auth_id"]}
        resp = RedirectResponse(f"/pedido/{oid}", status_code=303)
        resp.delete_cookie("cart")
        return resp

    @app.get("/pedido/{oid}", response_class=HTMLResponse)
    def confirmation(request: Request, oid: str) -> Response:
        o = orders.get(oid)
        if not o:
            return HTMLResponse("<h1>Pedido não encontrado</h1>", status_code=404)
        ld = {"@context": "https://schema.org", "@type": "Order", "orderNumber": oid,
              "orderStatus": "https://schema.org/OrderProcessing",
              "seller": {"@type": "Organization", "name": store["name"]},
              "price": f"{o['total_cents'] / 100:.2f}", "priceCurrency": "BRL",
              "orderDelivery": {"@type": "ParcelDelivery", "expectedArrivalUntil": f"P{o['eta_days']}D"}}
        return render(request, "confirmation", "confirmation.html", o=o, ld=json.dumps(ld, ensure_ascii=False))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.error("store error: %s", type(exc).__name__)
        return JSONResponse({"error": "internal_error"}, status_code=500)

    return app
