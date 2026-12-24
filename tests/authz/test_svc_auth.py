"""X-Svc-Auth entre serviços (MVP §3): HMAC do corpo + timestamp, janela 60s, nonce anti-replay.

1) Em processo, contra backend/common/svcauth.verify (determinístico).
2) Contra os serviços no ar (vault :8200, issuer_sim :8300), usando uma reimplementação independente do
   formato (lib/svcauth.py) e os segredos locais de backend/.secrets/services.env.
"""
from __future__ import annotations

import time

import httpx
import pytest

from lib import config, svcauth
from lib.backend_env import backend_module
from lib.services import require

SECRET = "s3cret-for-unit-tests-only-" + "q" * 16


@pytest.fixture(scope="module")
def sv():
    return backend_module("common.svcauth")


def _verify(sv, header, body=b"{}", method="POST", path="/v1/x", now=None, nonces=None, callers=None):
    return sv.verify(header, callers or {"api": SECRET}, method, path, body, nonces or sv.NonceCache(), now=now)


def test_unit_valid(sv):
    assert _verify(sv, svcauth.sign(SECRET, "api", "POST", "/v1/x", b"{}")) == "api"


def test_unit_interop_with_backend_signer(sv):
    h = sv.sign(SECRET, "api", "POST", "/v1/x", b"{}")
    assert _verify(sv, h) == "api"


@pytest.mark.parametrize("mutate", [
    lambda h: None,
    lambda h: "",
    lambda h: h.replace("v1;", "v2;"),
    lambda h: h.rsplit(";s=", 1)[0] + ";s=" + "0" * 64,
    lambda h: h.replace("caller=api", "caller=vault"),
    lambda h: h.replace("caller=api", "caller=evil"),
    lambda h: h.split(";n=")[0],
], ids=["missing", "empty", "version", "bad_sig", "caller_swap", "unknown_caller", "malformed"])
def test_unit_rejects_tampered_header(sv, mutate):
    h = mutate(svcauth.sign(SECRET, "api", "POST", "/v1/x", b"{}"))
    with pytest.raises(sv.SvcAuthError):
        _verify(sv, h, callers={"api": SECRET, "vault": "other-secret-xxxxxxxxxxxx"})


def test_unit_wrong_secret(sv):
    with pytest.raises(sv.SvcAuthError):
        _verify(sv, svcauth.sign("not-the-secret", "api", "POST", "/v1/x", b"{}"))


@pytest.mark.parametrize("delta", [-61, 61, -3600, 3600])
def test_unit_timestamp_window(sv, delta):
    h = svcauth.sign(SECRET, "api", "POST", "/v1/x", b"{}", ts=int(time.time()) + delta)
    with pytest.raises(sv.SvcAuthError):
        _verify(sv, h)


def test_unit_replayed_nonce(sv):
    nonces = sv.NonceCache()
    h = svcauth.sign(SECRET, "api", "POST", "/v1/x", b"{}")
    assert _verify(sv, h, nonces=nonces) == "api"
    with pytest.raises(sv.SvcAuthError):
        _verify(sv, h, nonces=nonces)


@pytest.mark.parametrize("field,value", [("body", b'{"a":2}'), ("method", "PUT"), ("path", "/v1/y")])
def test_unit_binding(sv, field, value):
    h = svcauth.sign(SECRET, "api", "POST", "/v1/x", b'{"a":1}')
    kw = {"body": b'{"a":1}', "method": "POST", "path": "/v1/x", field: value}
    with pytest.raises(sv.SvcAuthError):
        _verify(sv, h, **kw)


def test_unit_bad_sig_does_not_burn_nonce(sv):
    """Um atacante não deve conseguir 'queimar' nonces legítimos com assinaturas inválidas."""
    nonces = sv.NonceCache()
    good = svcauth.sign(SECRET, "api", "POST", "/v1/x", b"{}", nonce="ab" * 12)
    bad = good.rsplit(";s=", 1)[0] + ";s=" + "0" * 64
    with pytest.raises(sv.SvcAuthError):
        _verify(sv, bad, nonces=nonces)
    assert _verify(sv, good, nonces=nonces) == "api"


def test_unit_signer_refuses_empty_secret(sv):
    with pytest.raises(sv.SvcAuthError):
        sv.sign("", "api", "POST", "/v1/x", b"{}")


# --------------------------------------------------------------------------------------- serviços no ar
ZERO_UUID = "00000000-0000-0000-0000-000000000000"
TARGETS = [
    ("vault", config.VAULT_URL, "SVC_SECRET_API_VAULT", "api", "GET", f"/v1/users/{ZERO_UUID}/summary"),
    ("issuer_sim", config.ISSUER_URL, "SVC_SECRET_VAULT_ISSUER", "vault", "GET", "/v1/cards/ic_doesnotexist"),
]


@pytest.fixture(params=TARGETS, ids=[t[0] for t in TARGETS])
def target(request):
    name, url, secret_env, caller, method, path = request.param
    require(url, name)
    return url, config.backend_env().get(secret_env), caller, method, path


def _call(url, method, path, header=None):
    return httpx.request(method, url + path, headers={svcauth.HEADER: header} if header else {}, timeout=5)


def test_live_unsigned_rejected(target):
    url, _, _, method, path = target
    assert _call(url, method, path).status_code == 401


def test_live_garbage_rejected(target):
    url, _, caller, method, path = target
    h = f"v1;caller={caller};t={int(time.time())};n={'0' * 24};s={'f' * 64}"
    assert _call(url, method, path, h).status_code == 401


def test_live_valid_then_replay_then_stale(target):
    url, secret, caller, method, path = target
    if not secret:
        pytest.skip("segredo inter-serviço local indisponível")
    h = svcauth.sign(secret, caller, method, path, b"")
    first = _call(url, method, path, h)
    assert first.status_code not in (401, 403), f"assinatura válida recusada ({first.status_code})"
    assert _call(url, method, path, h).status_code == 401, "nonce reutilizado aceito"
    stale = svcauth.sign(secret, caller, method, path, b"", ts=int(time.time()) - 120)
    assert _call(url, method, path, stale).status_code == 401
    wrong_caller = svcauth.sign(secret, "store", method, path, b"")
    assert _call(url, method, path, wrong_caller).status_code == 401


def test_live_bound_to_loopback():
    import socket

    try:
        ips = {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        pytest.skip("sem IP de rede")
    for name, url, *_ in TARGETS:
        port = int(url.rsplit(":", 1)[-1])
        for ip in ips - {"127.0.0.1", "127.0.1.1"}:
            with socket.socket() as s:
                s.settimeout(0.5)
                assert s.connect_ex((ip, port)) != 0, f"{name} escuta em {ip}:{port} (deveria ser só 127.0.0.1)"
