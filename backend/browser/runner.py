"""Browser runner: one ephemeral Chromium per chat session (docs/MVP.md §6).

- `launch_persistent_context` on a fresh temp dir (deleted on close) so the injector can attach over CDP
  (loopback port) to exactly this session's browser. No storage survives the session.
- Egress: the browser may only reach the sandbox store origins (http://<id>.localhost:<port>). Everything
  else — other hosts, private/link-local IPs, file:, chrome:, data: subresources, downloads — is aborted.
  Real sites are never opened in this browser; they go through the read-only fetcher in `sources/`.
- Navigation lock: after a product is selected, only that store's origin is navigable.
- Redaction: screenshots mask cc fields, CPF, address inputs and every iframe before leaving the runner.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import socket
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import BrowserContext, Page, Playwright, Request, Route, async_playwright

from common.canonical import new_id
from common.settings import SANDBOX_DIR

log = logging.getLogger("browser")

REDACT_SELECTORS = [
    "input[autocomplete^='cc-']",
    "input[autocomplete*=' cc-']",
    "input[name*='cpf' i]",
    "input[autocomplete*='street-address']",
    "input[autocomplete*='postal-code']",
    "input[autocomplete*='address-level']",
    "input[autocomplete*='address-line']",
    "input[autocomplete$='name']",
    "iframe",
]
REDACTED_LABELS = {
    "checkout": ["endereço", "cpf", "nome"],
    "payment": ["número do cartão", "validade", "cvv", "nome no cartão", "endereço", "cpf", "iframes"],
}


def load_sandbox_stores() -> list[dict[str, Any]]:
    data = json.loads((SANDBOX_DIR / "stores.json").read_text(encoding="utf-8"))
    return list(data["stores"])


def store_origin(store: dict[str, Any]) -> str:
    return f"http://{store['host']}:{store['port']}"


def origin_of(url: str) -> str:
    p = urlsplit(url)
    port = f":{p.port}" if p.port else ""
    return f"{p.scheme}://{(p.hostname or '').lower()}{port}"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class NavigationBlocked(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Snapshot:
    url: str
    title: str
    html: str


@dataclass
class Frame:
    user_id: str
    png: bytes
    created: float


class FrameStore:
    """Redacted screenshots served by GET /frames/{id}.png (owner-only)."""

    def __init__(self, max_frames: int = 500, ttl_s: int = 3600) -> None:
        self._frames: dict[str, Frame] = {}
        self._max = max_frames
        self._ttl = ttl_s

    def put(self, user_id: str, png: bytes) -> str:
        now = time.time()
        for k, f in list(self._frames.items()):
            if now - f.created > self._ttl:
                del self._frames[k]
        while len(self._frames) >= self._max:
            del self._frames[next(iter(self._frames))]
        fid = new_id("fr", 12)
        self._frames[fid] = Frame(user_id, png, now)
        return fid

    def get(self, fid: str, user_id: str) -> bytes | None:
        f = self._frames.get(fid)
        return f.png if f and f.user_id == user_id else None


class BrowserSession:
    def __init__(self, pw: Playwright, allowed_origins: set[str]) -> None:
        self._pw = pw
        self._allowed = set(allowed_origins)
        self.locked_origin: str | None = None
        self.port = _free_port()
        self._dir = Path(tempfile.mkdtemp(prefix="ab-chromium-"))
        self.ctx: BrowserContext | None = None
        self.page: Page | None = None
        self.pages_opened = 0
        self.blocked_requests: list[str] = []

    @property
    def cdp_endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def start(self) -> None:
        self.ctx = await self._pw.chromium.launch_persistent_context(
            str(self._dir),
            headless=True,
            accept_downloads=False,
            java_script_enabled=True,
            service_workers="block",
            viewport={"width": 1280, "height": 860},
            locale="pt-BR",
            args=[f"--remote-debugging-port={self.port}", "--remote-debugging-address=127.0.0.1",
                  "--disable-features=Translate,OptimizationHints", "--no-first-run"],
        )
        await self.ctx.route("**/*", self._egress)
        self.page = self.ctx.pages[0] if self.ctx.pages else await self.ctx.new_page()

    async def _egress(self, route: Route, request: Request) -> None:
        url = request.url
        scheme = urlsplit(url).scheme
        if scheme in {"data", "blob"} and request.resource_type in {"image", "font", "stylesheet"}:
            await route.continue_()
            return
        if scheme in {"http", "https"} and origin_of(url) in self._allowed:
            if self.locked_origin is None or origin_of(url) == self.locked_origin:
                await route.continue_()
                return
        self.blocked_requests.append(origin_of(url) if scheme in {"http", "https"} else scheme)
        await route.abort("blockedbyclient")

    def lock_to(self, origin: str) -> None:
        if origin not in self._allowed:
            raise NavigationBlocked("origin_not_allowed")
        self.locked_origin = origin

    def _check(self, url: str) -> None:
        o = origin_of(url)
        if urlsplit(url).scheme not in {"http", "https"} or o not in self._allowed:
            raise NavigationBlocked("origin_not_allowed")
        if self.locked_origin and o != self.locked_origin:
            raise NavigationBlocked("navigation_locked_to_selected_store")

    async def snapshot(self) -> Snapshot:
        assert self.page is not None
        return Snapshot(url=self.page.url, title=(await self.page.title())[:120], html=await self.page.content())

    async def goto(self, url: str) -> Snapshot:
        assert self.page is not None
        self._check(url)
        self.pages_opened += 1
        await self.page.goto(url, wait_until="domcontentloaded", timeout=15_000)
        if origin_of(self.page.url) != origin_of(url):
            raise NavigationBlocked("redirected_off_origin")
        return await self.snapshot()

    async def submit_form(self, form_selector: str) -> Snapshot:
        """Submit a form on the current (locked) origin and wait for the next document."""
        assert self.page is not None
        self._check(self.page.url)
        form = self.page.locator(form_selector).first
        if await form.count() == 0:
            raise NavigationBlocked("form_not_found")
        async with self.page.expect_navigation(wait_until="domcontentloaded", timeout=20_000):
            await form.evaluate("f => f.requestSubmit ? f.requestSubmit() : f.submit()")
        self.pages_opened += 1
        return await self.snapshot()

    async def click_link(self, selector: str) -> Snapshot:
        assert self.page is not None
        href = await self.page.locator(selector).first.get_attribute("href")
        if not href:
            raise NavigationBlocked("link_not_found")
        base = origin_of(self.page.url)
        url = href if href.startswith("http") else base + href
        return await self.goto(url)

    async def screenshot_redacted(self) -> bytes:
        assert self.page is not None
        masks = [self.page.locator(sel) for sel in REDACT_SELECTORS]
        return await self.page.screenshot(type="png", mask=masks, mask_color="#0b0f19", full_page=False,
                                          animations="disabled", timeout=10_000)

    async def close(self) -> None:
        try:
            if self.ctx is not None:
                await self.ctx.close()
        finally:
            shutil.rmtree(self._dir, ignore_errors=True)


class BrowserPool:
    def __init__(self) -> None:
        self._pw: Playwright | None = None
        self._sessions: dict[str, BrowserSession] = {}
        self._lock = asyncio.Lock()
        self.stores = load_sandbox_stores()
        self.allowed_origins = {store_origin(s) for s in self.stores}

    async def get(self, chat_session_id: str) -> BrowserSession:
        async with self._lock:
            if self._pw is None:
                self._pw = await async_playwright().start()
            s = self._sessions.get(chat_session_id)
            if s is None:
                s = BrowserSession(self._pw, self.allowed_origins)
                await s.start()
                self._sessions[chat_session_id] = s
            return s

    async def close(self, chat_session_id: str) -> None:
        s = self._sessions.pop(chat_session_id, None)
        if s:
            await s.close()

    async def shutdown(self) -> None:
        for sid in list(self._sessions):
            await self.close(sid)
        if self._pw is not None:
            await self._pw.stop()
            self._pw = None
