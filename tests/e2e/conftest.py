"""Playwright contra a UI (WEB_URL, padrão http://localhost:3000 — WebAuthn não aceita IP como rpId).

Passkey real via autenticador virtual do Chromium (CDP WebAuthn.addVirtualAuthenticator).
Conta, endereço e cartão de teste são criados pela própria origem da UI (/api/* → FastAPI), no mesmo
contexto do navegador, para que os cookies sejam os da sessão da UI.
"""
from __future__ import annotations

import uuid

import pytest

from lib import config
from lib.canaries import canary_address
from lib.services import port_open

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="session")
def web_url():
    if not port_open(config.WEB_URL):
        pytest.skip(f"web não está no ar em {config.WEB_URL}")
    if not port_open(config.API_URL):
        pytest.skip(f"API não está no ar em {config.API_URL}")
    return config.WEB_URL


@pytest.fixture(scope="session")
def pw_browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"Chromium indisponível: {e}")
        yield b
        b.close()


REGISTER_PASSKEY_JS = r"""
async () => {
  const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  const unb64u = (s) => Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/') + '==='.slice((s.length+3)%4)), c => c.charCodeAt(0));
  const csrf = () => (document.cookie.match(/(?:^|; )ab_csrf=([^;]+)/)||[])[1] || '';
  const post = (p, body) => fetch('/api' + p, {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf()}, body: JSON.stringify(body||{})});
  let r = await post('/auth/register/options', {});
  if (!r.ok) return 'options ' + r.status + ' ' + await r.text();
  let o = await r.json(); o = o.publicKey || o.options || o;
  o.challenge = unb64u(o.challenge); o.user.id = unb64u(o.user.id);
  (o.excludeCredentials||[]).forEach(c => c.id = unb64u(c.id));
  const cred = await navigator.credentials.create({publicKey: o});
  const body = {credential: {id: cred.id, rawId: b64u(cred.rawId), type: cred.type, clientExtensionResults: {},
    response: {clientDataJSON: b64u(cred.response.clientDataJSON), attestationObject: b64u(cred.response.attestationObject),
               transports: cred.response.getTransports ? cred.response.getTransports() : []}}};
  r = await post('/auth/register/verify', body);
  return r.ok ? 'ok' : 'verify ' + r.status + ' ' + await r.text();
}
"""


@pytest.fixture
def ui(pw_browser, web_url):
    """Contexto novo + autenticador virtual + conta com passkey, endereço e cartão de teste."""
    ctx = pw_browser.new_context(base_url=web_url, locale="pt-BR")
    page = ctx.new_page()
    cdp = ctx.new_cdp_session(page)
    cdp.send("WebAuthn.enable")
    cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
        "protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True,
        "isUserVerified": True, "automaticPresenceSimulation": True}})
    page.goto("/")
    req = ctx.request
    req.get("/api/auth/csrf")
    csrf = next((c["value"] for c in ctx.cookies() if c["name"] == "ab_csrf"), "")
    h = {"X-CSRF-Token": csrf}
    email = f"e2e-{uuid.uuid4().hex[:10]}@test.agentic.local"
    r = req.post("/api/auth/password/register", data={"email": email, "password": "E2e!" + uuid.uuid4().hex}, headers=h)
    assert r.ok, f"registro: {r.status} {r.text()[:200]}"
    res = page.evaluate(REGISTER_PASSKEY_JS)
    assert res == "ok", f"passkey: {res}"
    h = {"X-CSRF-Token": next(c["value"] for c in ctx.cookies() if c["name"] == "ab_csrf")}
    assert req.post("/api/vault/addresses", data=canary_address(), headers=h).ok
    assert req.post("/api/vault/funding", data={"token": "tok_test_visa"}, headers=h).ok
    yield page
    ctx.close()


def by_tid(page, testid: str, fallback):
    loc = page.get_by_test_id(testid)
    return loc if loc.count() else fallback
