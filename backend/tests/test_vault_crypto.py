from __future__ import annotations

import os

import pytest
from cryptography.exceptions import InvalidTag

from vault import crypto
from vault.kms import LocalFileKms, load_index_key


@pytest.fixture
def kms(tmp_path):
    p = tmp_path / "kek.bin"
    p.write_bytes(os.urandom(32))
    p.chmod(0o600)
    return LocalFileKms(p)


def test_kek_file_must_be_0600(tmp_path):
    p = tmp_path / "kek.bin"
    p.write_bytes(os.urandom(32))
    p.chmod(0o644)
    with pytest.raises(RuntimeError):
        LocalFileKms(p)
    p.chmod(0o600)
    p.write_bytes(b"short")
    with pytest.raises(RuntimeError):
        load_index_key(p)


def test_dek_wrap_is_bound_to_user(kms):
    dek = crypto.new_dek()
    wrapped = crypto.wrap_dek(kms, "user-a", dek)
    assert crypto.unwrap_dek(kms, "user-a", wrapped) == dek
    with pytest.raises(InvalidTag):
        crypto.unwrap_dek(kms, "user-b", wrapped)


def test_record_encryption_aad_binding():
    dek = crypto.new_dek()
    aad = crypto.record_aad("user-a", "addr", "addr_1")
    nonce, ct = crypto.encrypt(dek, b'{"street":"Rua X"}', aad)
    assert b"Rua" not in ct
    assert crypto.decrypt(dek, nonce, ct, aad) == b'{"street":"Rua X"}'
    for other in (crypto.record_aad("user-b", "addr", "addr_1"), crypto.record_aad("user-a", "card", "addr_1"),
                  crypto.record_aad("user-a", "addr", "addr_2")):
        with pytest.raises(InvalidTag):
            crypto.decrypt(dek, nonce, ct, other)


def test_nonces_are_unique():
    dek = crypto.new_dek()
    aad = b"x"
    assert crypto.encrypt(dek, b"a", aad)[0] != crypto.encrypt(dek, b"a", aad)[0]


def test_blind_index_normalizes_and_is_keyed():
    k1, k2 = os.urandom(32), os.urandom(32)
    a = crypto.blind_index(k1, "u", "addr", "Rua  São João, 10")
    b = crypto.blind_index(k1, "u", "addr", "rua sao joao, 10")
    assert a == b
    assert crypto.blind_index(k2, "u", "addr", "rua sao joao, 10") != a
    assert crypto.blind_index(k1, "other", "addr", "rua sao joao, 10") != a
