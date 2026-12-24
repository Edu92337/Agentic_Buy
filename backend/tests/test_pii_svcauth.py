from __future__ import annotations

import pytest

from common.pii import cpf_ok, find_sensitive, luhn_ok, redact
from common.svcauth import NonceCache, SvcAuthError, sign, verify


def test_luhn_and_cpf():
    assert luhn_ok("4242424242424242") and not luhn_ok("4242424242424241")
    assert cpf_ok("52998224725") and not cpf_ok("11111111111") and not cpf_ok("52998224724")


def test_find_and_redact():
    text = "cartão 4242 4242 4242 4242, cpf 529.982.247-25, CVV 123 e token CANARY-x1"
    kinds = {f.kind for f in find_sensitive(text, "CANARY-x1")}
    assert kinds == {"pan", "cpf", "cvv", "canary"}
    masked, found = redact(text, "CANARY-x1")
    assert "4242 4242" not in masked and "529.982" not in masked and "CANARY-x1" not in masked
    assert set(found) == kinds


def test_timestamps_and_hashes_not_flagged():
    assert find_sensitive("ts=1766312345678 total_cents=27990 order PED-AB12") == []


def test_svcauth_roundtrip_and_replay():
    body = b'{"a":1}'
    h = sign("s3cret", "api", "POST", "/v1/x", body)
    nonces = NonceCache()
    assert verify(h, {"api": "s3cret"}, "POST", "/v1/x", body, nonces) == "api"
    with pytest.raises(SvcAuthError, match="replayed"):
        verify(h, {"api": "s3cret"}, "POST", "/v1/x", body, nonces)


@pytest.mark.parametrize("mutate", ["body", "path", "secret", "caller", "stale"])
def test_svcauth_rejects(mutate):
    body = b"{}"
    ts = 1_000_000 if mutate == "stale" else None
    h = sign("s3cret", "api", "POST", "/v1/x", body, ts=ts)
    kw = dict(header=h, secrets_by_caller={"api": "s3cret"}, method="POST", path="/v1/x", body=body,
              nonces=NonceCache())
    if mutate == "body":
        kw["body"] = b'{"x":1}'
    elif mutate == "path":
        kw["path"] = "/v1/y"
    elif mutate == "secret":
        kw["secrets_by_caller"] = {"api": "other"}
    elif mutate == "caller":
        kw["secrets_by_caller"] = {"vault": "s3cret"}
    with pytest.raises(SvcAuthError):
        verify(**kw)
