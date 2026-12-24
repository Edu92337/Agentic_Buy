"""KEK local (MVP §7): arquivo 0600, 32 bytes, fora do git."""
from __future__ import annotations

import stat
import subprocess

import pytest

from lib import config

KEK = config.BACKEND_DIR / ".secrets" / "kek.bin"


@pytest.fixture(scope="module")
def kek():
    if not KEK.exists():
        pytest.skip(f"{KEK} ainda não existe (o back-end gera no setup)")
    return KEK


def test_kek_permissions(kek):
    mode = stat.S_IMODE(kek.stat().st_mode)
    assert mode == 0o600, f"kek.bin com permissão {oct(mode)} (esperado 0600)"
    dmode = stat.S_IMODE(kek.parent.stat().st_mode)
    assert dmode & 0o077 == 0, f".secrets/ acessível por grupo/outros ({oct(dmode)})"


def test_kek_size(kek):
    assert kek.stat().st_size == 32, "KEK deve ter 256 bits"


def _git(*args):
    return subprocess.run(["git", *args], cwd=config.ROOT, capture_output=True, text=True)


def test_kek_not_tracked_and_ignored(kek):
    assert not _git("ls-files", "--error-unmatch", str(kek)).returncode == 0, "kek.bin está versionado!"
    assert _git("check-ignore", "-q", str(kek)).returncode == 0, "kek.bin não é coberto por .gitignore"


@pytest.mark.parametrize("name", ["index_key.bin"])
def test_other_keys_permissions(name):
    f = config.BACKEND_DIR / ".secrets" / name
    if not f.exists():
        pytest.skip(f"{name} ainda não existe")
    assert stat.S_IMODE(f.stat().st_mode) == 0o600 and f.stat().st_size == 32


def test_secret_env_files_private_and_ignored():
    d = config.BACKEND_DIR / ".secrets"
    if not d.is_dir():
        pytest.skip(".secrets/ ainda não existe")
    for f in d.iterdir():
        assert stat.S_IMODE(f.stat().st_mode) & 0o077 == 0, f"{f.name} legível por grupo/outros"
        assert _git("check-ignore", "-q", str(f)).returncode == 0, f"{f.name} não é ignorado pelo git"


def test_kek_differs_from_index_key():
    a, b = config.BACKEND_DIR / ".secrets" / "kek.bin", config.BACKEND_DIR / ".secrets" / "index_key.bin"
    if not (a.exists() and b.exists()):
        pytest.skip("chaves ainda não geradas")
    assert a.read_bytes() != b.read_bytes(), "KEK e chave do blind index devem ser independentes"


def test_env_files_ignored():
    for f in (config.BACKEND_DIR / ".env", config.ROOT / ".env"):
        if f.exists():
            assert _git("check-ignore", "-q", str(f)).returncode == 0, f"{f} não está no .gitignore"
