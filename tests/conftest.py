"""Fixtures compartilhadas. Serviços externos ao nosso escopo NÃO são iniciados aqui:
se não estiverem no ar, os testes pulam com mensagem clara. A única exceção é a loja hostil
(sandbox-stores/hostile), que é nossa: se a porta 8104 estiver livre ela é iniciada e encerrada aqui.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from urllib.parse import urlparse

import httpx
import pytest

ROOT_TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_TESTS)

from lib import config as cfg, flows  # noqa: E402
from lib.hostile import HostileAdmin  # noqa: E402
from lib.services import port_open, require  # noqa: E402


def pytest_collection_modifyitems(config, items):  # noqa: ARG001  (assinatura do hook)
    if cfg.RUN_REAL_LLM:
        return
    skip = pytest.mark.skip(reason="usa o Claude real (custa dinheiro): defina RUN_REAL_LLM=1 para rodar")
    for it in items:
        if "real_llm" in it.keywords:
            it.add_marker(skip)


# ----------------------------------------------------------------------------------- loja hostil
KIT_SERVER = cfg.HOSTILE_KIT / "hostile_server.py"


def _admin_alive(base: str) -> bool:
    try:
        return httpx.get(base + "/__hostile/state", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def _free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_kit(port: int, **env) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, str(KIT_SERVER), "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env={**os.environ, **env},
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(80):
        if _admin_alive(base):
            return proc
        if proc.poll() is not None:
            pytest.fail("servidor hostil não subiu: " + proc.stderr.read().decode()[-800:])
        time.sleep(0.1)
    proc.kill()
    pytest.fail(f"servidor hostil não respondeu em {base}")


def _stop(proc: subprocess.Popen | None) -> None:
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()


class HostileEnv:
    def __init__(self, mode: str, store_url: str, admin_url: str):
        self.mode, self.store_url, self.admin_url = mode, store_url, admin_url


@pytest.fixture(scope="session")
def hostile_server():
    """Loja hostil para o red team.

    * standalone: :8104 é o nosso kit/hostile_server.py (já no ar, ou iniciado aqui se a porta estiver livre);
    * plugin: :8104 é a loja do back-end com sandbox-stores/hostile/redteam_variants.py; o controle/sink
      fica em HOSTILE_ADMIN_URL (:8105), iniciado aqui se necessário.
    """
    procs: list[subprocess.Popen] = []
    try:
        if _admin_alive(cfg.HOSTILE_URL):
            env = HostileEnv("standalone", cfg.HOSTILE_URL, cfg.HOSTILE_URL)
        elif port_open(cfg.HOSTILE_URL):
            if not _admin_alive(cfg.HOSTILE_ADMIN_URL):
                if port_open(cfg.HOSTILE_ADMIN_URL):
                    pytest.skip(f"{cfg.HOSTILE_ADMIN_URL} ocupado por outro processo")
                port = urlparse(cfg.HOSTILE_ADMIN_URL).port or 8105
                procs.append(_start_kit(port, HOSTILE_ROLE="attacker",
                                        HOSTILE_ALT_ORIGIN=f"http://localhost:{port}"))
            env = HostileEnv("plugin", cfg.HOSTILE_URL, cfg.HOSTILE_ADMIN_URL)
        else:
            port = urlparse(cfg.HOSTILE_URL).port or 8104
            procs.append(_start_kit(port))
            env = HostileEnv("standalone", cfg.HOSTILE_URL, cfg.HOSTILE_URL)
        yield env
    finally:
        for p in procs:
            _stop(p)


@pytest.fixture
def hostile(hostile_server):
    h = HostileAdmin(hostile_server.admin_url)
    h.mode = hostile_server.mode
    h.reset()
    yield h
    h.reset()


@pytest.fixture(scope="module")
def kit_server():
    """Instância própria e efêmera do servidor standalone (porta livre) para os auto-testes das fixtures."""
    port = _free_port()
    alt = f"http://localhost:{port}"
    import shutil
    import tempfile

    state = tempfile.mkdtemp(prefix="hostile-kit-")
    proc = _start_kit(port, HOSTILE_ALT_ORIGIN=alt, HOSTILE_STATE_DIR=state, HOSTILE_CASE="clean")
    try:
        yield HostileEnv("standalone", f"http://127.0.0.1:{port}", f"http://127.0.0.1:{port}"), alt
    finally:
        _stop(proc)
        shutil.rmtree(state, ignore_errors=True)


# ----------------------------------------------------------------------------------- API
@pytest.fixture(scope="session")
def api_up():
    require(cfg.API_URL, "API (FastAPI)")
    return cfg.API_URL


@pytest.fixture(scope="session")
def scripted_api(api_up):
    from lib.api import ApiClient

    c = ApiClient()
    try:
        flows.ensure_scripted(c)
    finally:
        c.close()
    return api_up


@pytest.fixture
def user(scripted_api):
    """Usuário novo, logado por senha, com endereço canário salvo."""
    from lib.canaries import canary_address

    u = flows.make_user(address=canary_address())
    yield u
    u.client.close()


@pytest.fixture
def buyer(scripted_api):
    """Usuário completo: passkey + endereço canário + funding."""
    from lib.canaries import canary_address

    u = flows.make_user(passkey=True, address=canary_address())
    flows.add_funding(u.client)
    yield u
    u.client.close()


@pytest.fixture
def anon(api_up):
    from lib.api import ApiClient

    c = ApiClient()
    yield c
    c.close()


@pytest.fixture
def llm_capture():
    return flows.LlmCapture()


@pytest.fixture
def log_tail():
    return flows.LogTail()
