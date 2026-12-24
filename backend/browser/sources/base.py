"""Read-only fetcher for real sites. Purchasing/login/forms are impossible *by construction*:

- the only public method is `get()`; there is no POST/PUT/DELETE path and no cookie jar is kept;
- host allowlist per adapter, path allowlist per adapter, and robots.txt is honoured;
- ≤ 1 request/second per domain; generic User-Agent with no user data; no Referer/cookies sent;
- redirects are followed manually and re-checked (host, path, robots) at every hop;
- responses that look like captcha/antibot raise `Blocked` so the agent degrades to sandbox stores.
"""

from __future__ import annotations

import asyncio
import re
import time
import unicodedata
from dataclasses import dataclass, field
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx

from browser.sources.robots import DENY_ALL, Robots

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) AgenticBuyReader/0.1"
ROBOTS_UA = "agenticbuyreader"
_ANTIBOT = re.compile(r"captcha|are you a robot|cf-chl|challenge-platform|access denied|acesso negado|perimeterx",
                      re.I)


_MAX_BYTES = 4 * 1024 * 1024

# Words that mark an accessory; a listing with one is dropped unless the user asked for it ("capa iphone").
_ACCESSORY = {"capa", "capinha", "case", "pelicula", "película", "vidro", "carregador", "cabo", "suporte", "adesivo",
              "protetor", "skin", "bolsa", "pulseira", "fonte", "adaptador", "lente", "kit"}
_NOISE = {"de", "da", "do", "para", "pra", "com", "e", "o", "a", "um", "uma"}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def relevant(query: str, title: str) -> bool:
    """Every query term must appear in the title (as a whole token for numbers: "17" ≠ "170"), and an
    accessory word in the title must also be in the query. Deterministic, applied to every real source."""
    q = [w for w in re.findall(r"[a-z0-9]+", _fold(query)) if w not in _NOISE]
    t = set(re.findall(r"[a-z0-9]+", _fold(title)))
    if not q:
        return False
    if any((w not in t) if w.isdigit() or len(w) <= 3 else not any(x.startswith(w[:max(4, len(w) - 1)]) for x in t)
           for w in q):
        return False
    acc = {_fold(a) for a in _ACCESSORY}
    return not ((t & acc) - set(q))


class Blocked(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class RealListing:
    sku: str
    title: str
    price_cents: int
    url: str
    rating: float | None = None
    reviews: int | None = None
    shipping_days: int | None = None
    highlights: list[str] = field(default_factory=list)


class Source(Protocol):
    id: str
    name: str
    domain: str
    trust_score: int
    domain_age_days: int
    categories: frozenset[str]  # see agent/categories.py; "geral" = any category

    async def search(self, fetcher: ReadOnlyFetcher, query: str, limit: int) -> list[RealListing]: ...


class ReadOnlyFetcher:
    def __init__(self, allowed_hosts: set[str], allowed_paths: list[re.Pattern[str]], timeout: float = 12.0) -> None:
        self._hosts = {h.lower() for h in allowed_hosts}
        self._paths = allowed_paths
        self._robots: dict[str, Robots] = {}
        self._last: dict[str, float] = {}
        self._lock = asyncio.Lock()
        # F2: a jar whose policy accepts no cookie from any domain, so nothing set by a site is ever replayed.
        jar = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
        self._client = httpx.AsyncClient(
            timeout=timeout, follow_redirects=False, cookies=jar,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"},
        )

    def _check(self, url: str) -> None:
        p = urlsplit(url)
        if p.scheme != "https" or (p.hostname or "").lower() not in self._hosts:
            raise Blocked("host_not_allowed")
        path = p.path + (f"?{p.query}" if p.query else "")
        if not any(rx.match(path) for rx in self._paths):
            raise Blocked("path_not_allowed")

    async def _throttle(self, host: str) -> None:
        async with self._lock:
            wait = 1.0 - (time.monotonic() - self._last.get(host, 0.0))
            if wait > 0:
                await asyncio.sleep(wait)
            self._last[host] = time.monotonic()

    async def robots(self, host: str) -> Robots:
        rp = self._robots.get(host)
        if rp is None:
            await self._throttle(host)
            try:
                url = f"https://{host}/robots.txt"
                for _ in range(5):  # RFC 9309: follow up to five redirects (https only)
                    r = await self._client.get(url, headers={"Accept": "text/plain"})
                    loc = r.headers.get("location")
                    if r.status_code not in {301, 302, 303, 307, 308} or not loc:
                        break
                    url = urljoin(url, loc)
                    if urlsplit(url).scheme != "https":
                        break
                # RFC 9309: 4xx means "no restrictions"; 5xx / network failure means "assume full disallow".
                rp = Robots(r.text) if r.status_code == 200 else Robots("") if 400 <= r.status_code < 500 \
                    else DENY_ALL
            except httpx.HTTPError:
                rp = DENY_ALL  # fail closed
            finally:
                self._client.cookies.clear()
            self._robots[host] = rp
        return rp

    async def _robots_check(self, url: str) -> None:
        p = urlsplit(url)
        rp = await self.robots((p.hostname or "").lower())
        if rp.ai_optout():
            raise Blocked("ai_optout")
        if not rp.allowed(p.path + (f"?{p.query}" if p.query else ""), ROBOTS_UA):
            raise Blocked("robots_disallow")

    async def get(self, url: str, max_redirects: int = 3, accept: str = "text/html") -> str:
        for _ in range(max_redirects + 1):
            self._check(url)
            await self._robots_check(url)
            host = (urlsplit(url).hostname or "").lower()
            await self._throttle(host)
            try:
                r = await self._client.get(url, headers={"Accept": accept})
            except httpx.HTTPError as exc:
                raise Blocked("network_error") from exc
            finally:
                self._client.cookies.clear()
            if len(r.content) > _MAX_BYTES:
                raise Blocked("response_too_large")
            if r.status_code in {301, 302, 303, 307, 308} and "location" in r.headers:
                url = urljoin(url, r.headers["location"])
                continue
            if r.status_code in {403, 429, 503}:
                raise Blocked("antibot_or_rate_limited")
            if r.status_code not in {200, 206}:
                raise Blocked(f"http_{r.status_code}")
            text = r.text
            if len(text) < 2000 and _ANTIBOT.search(text):
                raise Blocked("antibot")
            return text
        raise Blocked("too_many_redirects")

    async def aclose(self) -> None:
        await self._client.aclose()
