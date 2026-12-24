"""Stores on VTEX, read through the public catalog search (`/api/catalog_system/pub/…`, the same JSON the store's
own pages load). GET only, no session, robots-compliant; only the search endpoint is on the path allowlist.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from browser.sources.base import Blocked, ReadOnlyFetcher, RealListing

_SEARCH = re.compile(r"^/api/catalog_system/pub/products/search\?ft=[A-Za-z0-9%._-]{1,160}&_from=0&_to=\d{1,2}$")
_SLUG = re.compile(r"^[a-z0-9-]{1,160}$")


def parse_listing(body: str, host: str, prefix: str, limit: int) -> list[RealListing]:
    try:
        items: Any = json.loads(body)
    except ValueError as exc:
        raise Blocked("unexpected_markup") from exc
    if not isinstance(items, list):
        raise Blocked("unexpected_markup")
    out: list[RealListing] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        slug, pid = str(it.get("linkText", "")), re.sub(r"\D", "", str(it.get("productId", "")))[:20]
        if not _SLUG.match(slug) or not pid:
            continue
        price: float | None = None
        for sku in it.get("items") or []:
            for seller in (sku.get("sellers") or []) if isinstance(sku, dict) else []:
                off = seller.get("commertialOffer") if isinstance(seller, dict) else None
                if not isinstance(off, dict) or not off.get("AvailableQuantity"):
                    continue
                p = off.get("Price")
                if isinstance(p, (int, float)) and p > 0 and (price is None or p < price):
                    price = float(p)
        if price is None:
            continue
        brand = str(it.get("brand", ""))[:30]
        if brand.lower() in {"não disponível", "nao disponivel", "genérico", "generico", ""}:
            brand = ""
        out.append(RealListing(sku=f"{prefix}-{pid}", title=str(it.get("productName", ""))[:200],
                               price_cents=round(price * 100), url=f"https://{host}/{slug}/p",
                               highlights=[brand] if brand else []))
        if len(out) >= limit:
            break
    return out


class Vtex:
    def __init__(self, id: str, name: str, host: str, trust_score: int, domain_age_days: int,
                 categories: frozenset[str]) -> None:
        self.id, self.name, self.domain = id, name, host
        self.trust_score, self.domain_age_days, self.categories = trust_score, domain_age_days, categories

    def fetcher(self) -> ReadOnlyFetcher:
        return ReadOnlyFetcher({self.domain}, [_SEARCH, re.compile(r"^/robots\.txt$")])

    async def search(self, fetcher: ReadOnlyFetcher, query: str, limit: int) -> list[RealListing]:
        q = " ".join(query.split())[:80]
        if not q:
            return []
        # Ask for more than `limit`: full-text search ranks accessories first; the caller filters for relevance.
        body = await fetcher.get(f"https://{self.domain}/api/catalog_system/pub/products/search"
                                 f"?ft={quote(q, safe='')}&_from=0&_to=29", accept="application/json")
        return parse_listing(body, self.domain, self.id, 30)


def vtex_stores() -> list[Vtex]:
    # Casa&Vídeo was removed: its robots.txt disallows /api/.
    return [Vtex("americanas", "Americanas", "www.americanas.com.br", 85, 9000, frozenset({"geral"})),
            Vtex("webcontinental", "WebContinental", "www.webcontinental.com.br", 78, 8000,
                 frozenset({"eletrodomesticos", "casa", "eletronicos", "informatica"})),
            Vtex("ibyte", "iByte", "www.ibyte.com.br", 78, 7000,
                 frozenset({"celulares", "eletronicos", "informatica"}))]
