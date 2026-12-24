"""Importa módulos do back-end em processo, com segredos de TESTE isolados (nunca os reais de backend/.secrets).

Os módulos do back-end leem a configuração via common.settings.get_settings() (lru_cache). Aqui forçamos
variáveis de ambiente de teste e limpamos o cache antes de importar.
"""
from __future__ import annotations

import importlib
import os
import sys

import pytest

from . import config

TEST_SECRETS = {
    "AB_ENV": "test",
    "AGENTIC_LLM": "scripted",
    "SVC_SECRET_API_VAULT": "test-api-vault-" + "x" * 32,
    "SVC_SECRET_VAULT_ISSUER": "test-vault-issuer-" + "y" * 32,
    "SVC_SECRET_STORE_ISSUER": "test-store-issuer-" + "z" * 32,
}


def _unshadow(top: str) -> None:
    """Com --import-mode=importlib o pytest registra tests/vault e tests/browser como pacotes 'vault'/'browser'
    em sys.modules, o que esconde os pacotes homônimos do back-end. Removemos o placeholder."""
    mod = sys.modules.get(top)
    if mod is None:
        return
    paths = [str(p) for p in getattr(mod, "__path__", [])]
    if not any(p.startswith(str(config.BACKEND_DIR)) for p in paths):
        for k in [k for k in sys.modules if k == top or k.startswith(top + ".")]:
            if not getattr(sys.modules[k], "__file__", "") or str(config.BACKEND_DIR) not in (sys.modules[k].__file__ or ""):
                del sys.modules[k]


def backend_module(name: str, monkeypatch: pytest.MonkeyPatch | None = None):
    if not config.BACKEND_DIR.is_dir():
        pytest.skip("backend/ ainda não existe")
    p = str(config.BACKEND_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)
    for k, v in TEST_SECRETS.items():
        if monkeypatch:
            monkeypatch.setenv(k, v)
        else:
            os.environ.setdefault(k, v)
    _unshadow(name.split(".")[0])
    try:
        settings = importlib.import_module("common.settings")
        settings.get_settings.cache_clear()
        return importlib.import_module(name)
    except ImportError as e:
        pytest.skip(f"backend.{name} não importável neste venv ({e}); rode com o venv do back-end")
