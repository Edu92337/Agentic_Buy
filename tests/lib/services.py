"""Detecção de serviços: testes pulam com mensagem clara quando um componente não está no ar."""
from __future__ import annotations

import functools
import socket
from urllib.parse import urlparse

import httpx
import pytest


@functools.lru_cache(maxsize=64)
def port_open(url: str, timeout: float = 0.5) -> bool:
    u = urlparse(url)
    host, port = u.hostname or "127.0.0.1", u.port or (443 if u.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def http_ok(url: str, path: str = "/healthz", timeout: float = 2.0) -> bool:
    try:
        r = httpx.get(url.rstrip("/") + path, timeout=timeout)
        return r.status_code < 500
    except httpx.HTTPError:
        return False


def require(url: str, name: str, path: str = "/healthz") -> None:
    if not port_open(url):
        pytest.skip(f"{name} não está no ar em {url} (suba o serviço; ver docs/MVP.md §3)")
    if path and not http_ok(url, path):
        pytest.skip(f"{name} em {url} não respondeu {path}")
