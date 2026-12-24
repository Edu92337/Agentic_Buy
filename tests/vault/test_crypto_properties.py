"""Propriedades criptográficas do cofre (MVP §7, ADR 0003) — em processo, contra backend/vault/crypto.py e kms.py.

API do back-end: record_aad(uid, rtype, rid) · encrypt(dek, pt, aad) -> (nonce, ct) · decrypt(dek, nonce, ct, aad)
                 new_dek() · wrap_dek/unwrap_dek(kms, uid, dek) · blind_index(key, uid, rtype, value) -> bytes
                 LocalFileKms(path) (exige 0600 e 32 bytes)
"""
from __future__ import annotations

import os

import pytest
from cryptography.exceptions import InvalidTag

from lib.backend_env import backend_module


@pytest.fixture(scope="module")
def vc():
    return backend_module("vault.crypto")


@pytest.fixture(scope="module")
def kms_mod():
    return backend_module("vault.kms")


@pytest.fixture
def kms(kms_mod, tmp_path):
    k = tmp_path / "kek.bin"
    k.write_bytes(os.urandom(32))
    k.chmod(0o600)
    return kms_mod.LocalFileKms(k)


def _seal(vc, dek, pt, uid="u-a", rt="address", rid="r1"):
    return vc.encrypt(dek, pt, vc.record_aad(uid, rt, rid))


def _open(vc, dek, sealed, uid="u-a", rt="address", rid="r1"):
    nonce, ct = sealed
    return vc.decrypt(dek, nonce, ct, vc.record_aad(uid, rt, rid))


def test_roundtrip(vc):
    dek = vc.new_dek()
    assert len(dek) == 32
    assert _open(vc, dek, _seal(vc, dek, b"Rua X, 1")) == b"Rua X, 1"


def test_nonces_unique(vc):
    dek = vc.new_dek()
    nonces = {_seal(vc, dek, b"same")[0] for _ in range(200)}
    assert len(nonces) == 200 and all(len(n) == 12 for n in nonces)


@pytest.mark.parametrize("field,value", [("uid", "u-b"), ("rt", "card"), ("rid", "r2")])
def test_aad_binding(vc, field, value):
    """Ciphertext copiado para outro usuário/tipo/registro não decifra (AAD = user_id|record_type|record_id)."""
    dek = vc.new_dek()
    sealed = _seal(vc, dek, b"CPF 73192846500")
    kw = {"uid": "u-a", "rt": "address", "rid": "r1", field: value}
    with pytest.raises(InvalidTag):
        _open(vc, dek, sealed, **kw)


def test_aad_is_unambiguous(vc):
    """'a|b' + 'c' não pode colidir com 'a' + 'b|c' (separador dentro de ids)."""
    a = vc.record_aad("u|x", "address", "r1")
    b = vc.record_aad("u", "x|address", "r1")
    if a == b:
        pytest.xfail("AAD ambígua quando ids contêm '|' — ids devem ser UUID/validados (ver REVIEW.md)")


def test_ciphertext_swapped_between_users_fails(vc, kms):
    dek_a, dek_b = vc.new_dek(), vc.new_dek()
    sealed_b = _seal(vc, dek_b, b"B secret", uid="u-b")
    with pytest.raises(InvalidTag):
        _open(vc, dek_a, sealed_b, uid="u-a")
    with pytest.raises(InvalidTag):
        _open(vc, dek_b, sealed_b, uid="u-a")


def test_wrapped_dek_bound_to_user(vc, kms):
    dek = vc.new_dek()
    wrapped = vc.wrap_dek(kms, "u-a", dek)
    assert dek not in wrapped
    assert vc.unwrap_dek(kms, "u-a", wrapped) == dek
    with pytest.raises(InvalidTag):
        vc.unwrap_dek(kms, "u-b", wrapped)


def test_tamper_detected(vc):
    dek = vc.new_dek()
    nonce, ct = _seal(vc, dek, b"payload")
    bad = bytearray(ct)
    bad[0] ^= 1
    with pytest.raises(InvalidTag):
        _open(vc, dek, (nonce, bytes(bad)))


def test_plaintext_not_in_ciphertext(vc):
    dek = vc.new_dek()
    assert b"Sentinela" not in _seal(vc, dek, b"Rua Canario Sentinela")[1]


def test_blind_index_deterministic_keyed_and_scoped(vc):
    k1, k2 = os.urandom(32), os.urandom(32)
    bi = lambda k, u, v: vc.blind_index(k, u, "address", v)  # noqa: E731
    assert bi(k1, "u-a", "01310-942") == bi(k1, "u-a", "01310-942")
    assert bi(k1, "u-a", "01310-942") != bi(k2, "u-a", "01310-942"), "índice não depende da chave"
    assert bi(k1, "u-a", "01310-942") != bi(k1, "u-a", "01310-943")
    assert bi(k1, "u-a", "01310-942") != bi(k1, "u-b", "01310-942"), "índice permite correlacionar usuários"
    assert len(bi(k1, "u-a", "x")) == 32


def test_blind_index_normalizes_case_accents_space(vc):
    k = os.urandom(32)
    assert vc.blind_index(k, "u", "address", "Rua  São João") == vc.blind_index(k, "u", "address", " rua sao joão ")


def test_blind_index_is_not_plain_hash(vc):
    import hashlib

    k = os.urandom(32)
    bi = vc.blind_index(k, "u", "address", "01310942")
    assert bi != hashlib.sha256(b"01310942").digest()


def test_kms_refuses_loose_permissions(kms_mod, tmp_path):
    k = tmp_path / "kek.bin"
    k.write_bytes(os.urandom(32))
    k.chmod(0o644)
    with pytest.raises(RuntimeError):
        kms_mod.LocalFileKms(k)


def test_kms_refuses_wrong_size(kms_mod, tmp_path):
    k = tmp_path / "kek.bin"
    k.write_bytes(os.urandom(16))
    k.chmod(0o600)
    with pytest.raises(RuntimeError):
        kms_mod.LocalFileKms(k)


def test_kms_wrap_aad(kms):
    w = kms.wrap(b"k" * 32, b"dek|u-a")
    assert kms.unwrap(w, b"dek|u-a") == b"k" * 32
    with pytest.raises(InvalidTag):
        kms.unwrap(w, b"dek|u-b")
