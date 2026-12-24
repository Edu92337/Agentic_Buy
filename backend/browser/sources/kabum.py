"""KaBuM! read-only search adapter (search page → __NEXT_DATA__ JSON; GET only; robots-compliant)."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any
from urllib.parse import quote

from browser.sources.base import Blocked, ReadOnlyFetcher, RealListing

HOST = "www.kabum.com.br"
# F1: only the search entry point and the category listing it redirects to (search-term required); account,
# cart and checkout prefixes are refused even if a redirect points there. Product pages are links only, never fetched.
_DENY = r"(?!(?:minha-conta|login|cadastro|carrinho|checkout|pedido|pagamento|api)(?:/|\?|$))"
ALLOWED_PATHS = [re.compile(r"^/busca/[a-z0-9-]{1,80}$"),
                 re.compile(r"^/" + _DENY + r"[a-z0-9-]+(/[a-z0-9-]+){0,4}\?search-term=[a-z0-9-]{1,80}$"),
                 re.compile(r"^/robots\.txt$")]
_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def slugify(q: str) -> str:
    q = unicodedata.normalize("NFKD", q.lower())
    q = "".join(c for c in q if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", q).strip("-")[:80]


def parse_listing(html: str, limit: int) -> list[RealListing]:
    m = _NEXT.search(html)
    if not m:
        raise Blocked("unexpected_markup")
    try:
        data: Any = json.loads(m.group(1))
        page = data["props"]["pageProps"]["data"]
        if isinstance(page, dict) and page.get("type") == "search" and "catalogServer" not in page:
            return []  # search page with zero hits
        items = page["catalogServer"]["data"] or []
    except (ValueError, KeyError, TypeError) as exc:
        raise Blocked("unexpected_markup") from exc
    out: list[RealListing] = []
    for it in items:
        if not isinstance(it, dict) or not it.get("available", True):
            continue
        price = it.get("priceWithDiscount") or it.get("price")
        try:
            cents = round(float(str(price)) * 100)
            code = int(it["code"])
        except (TypeError, ValueError, KeyError):
            continue
        slug = re.sub(r"[^a-z0-9-]", "", str(it.get("friendlyName", "")))[:120]
        out.append(RealListing(
            sku=f"kabum-{code}", title=str(it.get("name", ""))[:200], price_cents=cents,
            url=f"https://{HOST}/produto/{code}/{slug}" if slug else f"https://{HOST}/produto/{code}",
            rating=float(it["rating"]) if isinstance(it.get("rating"), (int, float)) else None,
            reviews=int(it["ratingCount"]) if isinstance(it.get("ratingCount"), int) else None,
        ))
        if len(out) >= limit:
            break
    return out


class Kabum:
    id = "kabum"
    name = "KaBuM!"
    domain = HOST
    trust_score = 90
    domain_age_days = 9000
    categories = frozenset({"informatica", "eletronicos", "celulares", "games"})

    @staticmethod
    def fetcher() -> ReadOnlyFetcher:
        return ReadOnlyFetcher({HOST}, ALLOWED_PATHS)

    async def search(self, fetcher: ReadOnlyFetcher, query: str, limit: int) -> list[RealListing]:
        slug = slugify(query)
        if not slug:
            return []
        html = await fetcher.get(f"https://{HOST}/busca/{quote(slug)}")
        return parse_listing(html, limit)
