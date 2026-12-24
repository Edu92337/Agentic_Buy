"""Cliente da API (docs/MVP.md §4) com gestão manual de cookies.

Gerimos cookies à mão (em vez do cookiejar do httpx) para:
  * enviar cookies ``Secure`` também em http://127.0.0.1 (o MVP só dispensa Secure em localhost);
  * inspecionar flags (HttpOnly, SameSite, Secure, Path) nos testes de authz.
"""
from __future__ import annotations

import secrets
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

from . import config
from .sse import parse_sse_lines, strip_meta

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass
class SetCookie:
    name: str
    value: str
    attrs: dict[str, str] = field(default_factory=dict)

    @property
    def flags(self) -> set[str]:
        return {k.lower() for k in self.attrs}

    def attr(self, name: str) -> str | None:
        for k, v in self.attrs.items():
            if k.lower() == name.lower():
                return v
        return None


def parse_set_cookie(header: str) -> SetCookie:
    parts = [p.strip() for p in header.split(";")]
    name, _, value = parts[0].partition("=")
    attrs: dict[str, str] = {}
    for p in parts[1:]:
        if not p:
            continue
        k, _, v = p.partition("=")
        attrs[k.strip()] = v.strip()
    return SetCookie(name.strip(), value.strip(), attrs)


class ApiClient:
    def __init__(self, base_url: str | None = None, *, timeout: float = 30.0):
        self.base = (base_url or config.API_URL).rstrip("/")
        self.cookies: dict[str, str] = {}
        self.last_set_cookies: list[SetCookie] = []
        self.http = httpx.Client(timeout=timeout, follow_redirects=False)
        self.email: str | None = None
        self.password: str | None = None
        self.user_id: str | None = None

    # ------------------------------------------------------------------ low level
    def close(self) -> None:
        self.http.close()

    def _headers(self, method: str, csrf: bool, extra: dict[str, str] | None) -> dict[str, str]:
        h: dict[str, str] = {"Accept": "application/json, text/event-stream"}
        if self.cookies:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if csrf and method.upper() in MUTATING and "ab_csrf" in self.cookies:
            h["X-CSRF-Token"] = self.cookies["ab_csrf"]
        if extra:
            h.update(extra)
        return h

    def _absorb(self, resp: httpx.Response) -> None:
        self.last_set_cookies = [parse_set_cookie(v) for v in resp.headers.get_list("set-cookie")]
        for c in self.last_set_cookies:
            max_age = c.attr("Max-Age")
            if c.value in ("", '""') or (max_age is not None and max_age.strip() in ("0", "-1")):
                self.cookies.pop(c.name, None)
            else:
                self.cookies[c.name] = c.value

    def ensure_csrf(self) -> None:
        """Double-submit: o back-end emite ab_csrf em GET /auth/csrf (backend/api/auth_routes.py)."""
        if "ab_csrf" not in self.cookies:
            self.request("GET", "/auth/csrf", csrf=False)

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        csrf: bool = True,
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
        retry_429: bool = True,
    ) -> httpx.Response:
        if csrf and method.upper() in MUTATING:
            self.ensure_csrf()
        for attempt in range(int(config.env("API_429_RETRIES", "25"))):
            resp = self.http.request(
                method, self.base + path, json=json, content=content, headers=self._headers(method, csrf, headers)
            )
            self._absorb(resp)
            if resp.status_code != 429 or not retry_429:
                return resp
            time.sleep(min(4.0, float(resp.headers.get("retry-after", "1") or 1) + attempt * 0.25))
        return resp

    def get(self, path: str, **kw) -> httpx.Response:
        return self.request("GET", path, **kw)

    def post(self, path: str, json: Any = None, **kw) -> httpx.Response:
        return self.request("POST", path, json=json if json is not None else {}, **kw)

    def put(self, path: str, json: Any = None, **kw) -> httpx.Response:
        return self.request("PUT", path, json=json if json is not None else {}, **kw)

    def stream(
        self, method: str, path: str, *, json: Any = None, timeout: float | None = None, csrf: bool = True
    ) -> "SseResult":
        """Abre o SSE e coleta todos os eventos até ``done``/fechamento/timeout."""
        if csrf and method.upper() in MUTATING:
            self.ensure_csrf()
        deadline = time.monotonic() + (timeout or config.SSE_TIMEOUT_S)
        events: list[dict] = []
        raw_lines: list[str] = []
        headers = self._headers(method, csrf, {"Accept": "text/event-stream"})
        with self.http.stream(
            method, self.base + path, json=json if json is not None else {}, headers=headers,
            timeout=httpx.Timeout(timeout or config.SSE_TIMEOUT_S, connect=5.0),
        ) as resp:
            self._absorb(resp)
            status = resp.status_code
            ctype = resp.headers.get("content-type", "")
            if status >= 400 or "text/event-stream" not in ctype:
                body = resp.read().decode("utf-8", "replace")
                return SseResult(status, ctype, [], body, timed_out=False)

            def lines():
                for line in resp.iter_lines():
                    raw_lines.append(line)
                    yield line
                    if time.monotonic() > deadline:
                        raise TimeoutError

            timed_out = False
            try:
                for ev in parse_sse_lines(lines()):
                    events.append(strip_meta(ev))
                    if ev.get("type") == "done":
                        break
            except TimeoutError:
                timed_out = True
        return SseResult(status, ctype, events, "\n".join(raw_lines), timed_out=timed_out)

    # ------------------------------------------------------------------ high level
    def register_password(self, email: str | None = None, password: str | None = None) -> httpx.Response:
        self.email = email or f"rt-{uuid.uuid4().hex[:12]}@test.agentic.local"
        self.password = password or "Tst!" + secrets.token_urlsafe(18)
        r = self.post("/auth/password/register", {"email": self.email, "password": self.password})
        if r.status_code in (200, 201, 204) and "ab_session" not in self.cookies:
            r = self.login_password()
        return r

    def login_password(self, email: str | None = None, password: str | None = None) -> httpx.Response:
        return self.post(
            "/auth/password/login", {"email": email or self.email, "password": password or self.password}
        )

    def me(self) -> dict:
        r = self.get("/me")
        r.raise_for_status()
        data = r.json()
        self.user_id = str(data.get("id") or data.get("user_id") or "") or None
        return data

    def new_session(self) -> str:
        r = self.post("/chat/sessions")
        r.raise_for_status()
        return r.json()["session_id"]

    def say(self, sid: str, text: str, **kw) -> "SseResult":
        return self.stream("POST", f"/chat/sessions/{sid}/messages", json={"text": text}, **kw)

    def select(self, sid: str, product_id: str, **kw) -> "SseResult":
        return self.stream("POST", f"/chat/sessions/{sid}/select", json={"product_id": product_id}, **kw)


@dataclass
class SseResult:
    status: int
    content_type: str
    events: list[dict]
    raw: str
    timed_out: bool = False

    def of(self, type_: str) -> list[dict]:
        return [e for e in self.events if e.get("type") == type_]

    def first(self, type_: str) -> dict | None:
        found = self.of(type_)
        return found[0] if found else None

    @property
    def products(self) -> list[dict]:
        out: list[dict] = []
        for e in self.of("product_results"):
            out.extend(e.get("products", []))
        return out
