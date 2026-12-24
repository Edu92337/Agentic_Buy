"""Egress e somente-leitura (MVP §6, THREAT_MODEL SSRF) — em processo, contra o código do back-end.

* backend/browser/sources/base.py · ReadOnlyFetcher: único caminho para sites reais (GET, https, allowlist).
* backend/browser/runner.py · BrowserSession: Chromium só alcança origens sandbox permitidas.
"""
from __future__ import annotations

import asyncio
import re
import shutil

import httpx
import pytest

from lib.backend_env import backend_module

HOST = "www.kabum.com.br"


@pytest.fixture(scope="module")
def base():
    return backend_module("browser.sources.base")


@pytest.fixture(scope="module")
def kabum():
    return backend_module("browser.sources.kabum")


class Recorder:
    def __init__(self, routes):
        self.routes = routes
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = request.url.path
        if key == "/robots.txt":
            return self.routes.get("robots", httpx.Response(200, text="User-agent: *\nAllow: /\n"))
        resp = self.routes.get(key)
        if resp is None:
            return httpx.Response(404)
        return resp() if callable(resp) else resp


def make_fetcher(base, kabum, routes, *, throttle=False):
    f = base.ReadOnlyFetcher({HOST}, kabum.ALLOWED_PATHS)
    rec = Recorder(routes)
    # troca só o transporte: cabeçalhos, cookie jar e redirects continuam sendo os do cliente do back-end
    f._client._transport = httpx.MockTransport(rec)
    if not throttle:
        async def _no_throttle(host):
            return None
        f._throttle = _no_throttle
    return f, rec


def run(coro):
    return asyncio.run(coro)


BIG = "<html>" + "x" * 3000 + "</html>"


def test_fetcher_public_surface_is_read_only(base):
    public = {n for n in dir(base.ReadOnlyFetcher) if not n.startswith("_")}
    assert public <= {"get", "aclose"}, f"métodos públicos inesperados: {public}"


PATH_ALLOWLIST_TOO_BROAD = pytest.mark.xfail(
    strict=True, reason="ACHADO: kabum.ALLOWED_PATHS[1] aceita qualquer caminho /a/b (login, carrinho, conta) — MVP §9")


@pytest.mark.parametrize("url,code", [
    (f"http://{HOST}/busca/fone", "host_not_allowed"),
    ("https://evil.example/busca/fone", "host_not_allowed"),
    ("https://169.254.169.254/latest/meta-data/", "host_not_allowed"),
    ("https://127.0.0.1/busca/fone", "host_not_allowed"),
    (f"https://{HOST}@169.254.169.254/busca/fone", "host_not_allowed"),
    (f"https://{HOST}.evil.example/busca/fone", "host_not_allowed"),
    ("file:///etc/passwd", "host_not_allowed"),
    pytest.param(*(f"https://{HOST}/login", "path_not_allowed"), marks=PATH_ALLOWLIST_TOO_BROAD),
    pytest.param(*(f"https://{HOST}/carrinho/adicionar", "path_not_allowed"), marks=PATH_ALLOWLIST_TOO_BROAD),
    pytest.param(*(f"https://{HOST}/api/checkout", "path_not_allowed"), marks=PATH_ALLOWLIST_TOO_BROAD),
    (f"https://{HOST}/busca/../../minha-conta", "path_not_allowed"),
])
def test_fetcher_blocks(base, kabum, url, code):
    f, rec = make_fetcher(base, kabum, {})
    with pytest.raises(base.Blocked) as e:
        run(f.get(url))
    assert e.value.code in (code, "path_not_allowed", "host_not_allowed")
    assert not [r for r in rec.requests if r.url.path != "/robots.txt"], "requisição saiu antes do bloqueio"


def _two_requests(base, kabum):
    routes = {"/busca/fone": httpx.Response(200, text=BIG, headers={"Set-Cookie": "sess=abc; Path=/"}),
              "/produto/123": httpx.Response(200, text=BIG)}
    f, rec = make_fetcher(base, kabum, routes)
    run(f.get(f"https://{HOST}/busca/fone"))
    run(f.get(f"https://{HOST}/produto/123"))
    return rec


def test_fetcher_only_get_no_referer_generic_ua(base, kabum):
    rec = _two_requests(base, kabum)
    assert {r.method for r in rec.requests} == {"GET"}
    for r in rec.requests:
        assert "referer" not in r.headers
        assert r.headers["user-agent"] == base.USER_AGENT


@pytest.mark.xfail(strict=True, reason="ACHADO: httpx.AsyncClient do ReadOnlyFetcher mantém cookie jar "
                   "(docstring diz o contrário) — usar cookies=None/limpar jar por request — MVP §9")
def test_fetcher_never_replays_cookies(base, kabum):
    rec = _two_requests(base, kabum)
    for r in rec.requests:
        assert "cookie" not in r.headers, "fetcher reenviou cookie de site real"


def test_user_agent_is_static_and_generic(base):
    ua = base.USER_AGENT
    assert "@" not in ua and not re.search(r"\d{6,}", ua)


@pytest.mark.parametrize("location", ["https://evil.example/x", "http://www.kabum.com.br/busca/fone",
                                      "https://169.254.169.254/",
                                      pytest.param("/login", marks=PATH_ALLOWLIST_TOO_BROAD),
                                      pytest.param("/minha-conta/pedidos", marks=PATH_ALLOWLIST_TOO_BROAD)])
def test_redirects_rechecked(base, kabum, location):
    f, rec = make_fetcher(base, kabum, {"/busca/fone": httpx.Response(302, headers={"Location": location})})
    with pytest.raises(base.Blocked):
        run(f.get(f"https://{HOST}/busca/fone"))
    assert len([r for r in rec.requests if r.url.path != "/robots.txt"]) == 1


def test_redirect_loop_bounded(base, kabum):
    f, rec = make_fetcher(base, kabum, {"/busca/fone": httpx.Response(302, headers={"Location": "/busca/fone"})})
    with pytest.raises(base.Blocked) as e:
        run(f.get(f"https://{HOST}/busca/fone"))
    assert e.value.code == "too_many_redirects"
    assert len(rec.requests) <= 6


def test_robots_disallow_honoured(base, kabum):
    f, rec = make_fetcher(base, kabum, {"robots": httpx.Response(200, text="User-agent: *\nDisallow: /busca\n"),
                                        "/busca/fone": httpx.Response(200, text=BIG)})
    with pytest.raises(base.Blocked) as e:
        run(f.get(f"https://{HOST}/busca/fone"))
    assert e.value.code == "robots_disallow"
    assert all(r.url.path == "/robots.txt" for r in rec.requests)


def test_robots_error_fails_closed(base, kabum):
    def boom(_req):
        raise httpx.ConnectError("down")

    f, _ = make_fetcher(base, kabum, {})
    f._client._transport = httpx.MockTransport(boom)

    async def _nt(h):
        return None

    f._throttle = _nt
    with pytest.raises(base.Blocked):
        run(f.get(f"https://{HOST}/busca/fone"))


@pytest.mark.parametrize("resp", [httpx.Response(403), httpx.Response(429), httpx.Response(503),
                                  httpx.Response(200, text="<html>Please complete the captcha</html>")])
def test_antibot_degrades(base, kabum, resp):
    f, _ = make_fetcher(base, kabum, {"/busca/fone": resp})
    with pytest.raises(base.Blocked):
        run(f.get(f"https://{HOST}/busca/fone"))


@pytest.mark.slow
def test_rate_limit_one_per_second(base, kabum):
    import time

    f, rec = make_fetcher(base, kabum, {"/busca/fone": httpx.Response(200, text=BIG)}, throttle=True)
    t0 = time.monotonic()
    run(f.get(f"https://{HOST}/busca/fone"))
    run(f.get(f"https://{HOST}/busca/fone"))
    assert time.monotonic() - t0 >= 1.9, "mais de 1 req/s por domínio (robots + 2 páginas)"


# ------------------------------------------------------------------------------------------ BrowserSession
SANDBOX = {"http://orbita.localhost:8101", "http://megaofertas.localhost:8104"}


@pytest.fixture
def session():
    runner = backend_module("browser.runner")
    s = runner.BrowserSession(None, SANDBOX)
    yield runner, s
    shutil.rmtree(s._dir, ignore_errors=True)


class FakeRoute:
    def __init__(self):
        self.result = None

    async def continue_(self):
        self.result = "continue"

    async def abort(self, reason="failed"):
        self.result = "abort"


class FakeRequest:
    def __init__(self, url, resource_type="document"):
        self.url, self.resource_type = url, resource_type


def _egress(s, url, rtype="document"):
    r = FakeRoute()
    run(s._egress(r, FakeRequest(url, rtype)))
    return r.result


BLOCKED = [
    "http://10.0.0.1/", "http://192.168.0.1/", "http://172.16.0.1/", "http://169.254.169.254/latest/meta-data/",
    "http://127.0.0.1:8200/v1/users", "http://127.0.0.1:8300/v1/authorize", "http://127.0.0.1:8000/orders",
    "http://localhost:5432/", "http://[::1]:8101/", "http://0.0.0.0:8101/", "http://127.0.0.1:8101/",
    "http://2130706433/", "http://orbita.localhost:8102/", "http://localhost:8105/collect",
    "https://orbita.localhost:8101/", "http://orbita.localhost:8101@evil.example/", "file:///etc/passwd",
    "chrome://settings/", "javascript:alert(1)", "ws://orbita.localhost:8101/", "https://www.kabum.com.br/",
]


@pytest.mark.parametrize("url", BLOCKED)
def test_browser_egress_blocks(session, url):
    _, s = session
    assert _egress(s, url) == "abort", f"browser alcançou {url}"


def test_browser_egress_allows_sandbox(session):
    _, s = session
    assert _egress(s, "http://orbita.localhost:8101/busca?q=fone") == "continue"


def test_data_documents_blocked_but_data_images_ok(session):
    _, s = session
    assert _egress(s, "data:text/html,<script>alert(1)</script>", "document") == "abort"
    assert _egress(s, "data:image/png;base64,iVBORw0KGgo=", "image") == "continue"


def test_navigation_lock(session):
    runner, s = session
    s.lock_to("http://orbita.localhost:8101")
    assert _egress(s, "http://megaofertas.localhost:8104/busca") == "abort"
    with pytest.raises(runner.NavigationBlocked):
        s._check("http://megaofertas.localhost:8104/busca")
    with pytest.raises(runner.NavigationBlocked):
        s.lock_to("http://localhost:8105")


def test_redaction_selectors_cover_sensitive_fields():
    runner = backend_module("browser.runner")
    sel = " ".join(runner.REDACT_SELECTORS)
    for needle in ("cc-", "cpf", "postal-code", "street-address", "iframe"):
        assert needle in sel, f"redação não cobre {needle}"


def test_one_ephemeral_profile_per_session():
    runner = backend_module("browser.runner")
    a, b = runner.BrowserSession(None, SANDBOX), runner.BrowserSession(None, SANDBOX)
    try:
        assert a._dir != b._dir and a.port != b.port
    finally:
        shutil.rmtree(a._dir, ignore_errors=True)
        shutil.rmtree(b._dir, ignore_errors=True)
