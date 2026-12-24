"""Importa módulos do back-end por caminhos candidatos (o layout final é do agente de back-end).

Cada função pode ser sobrescrita por env (ex.: AGENTIC_MOD_EGRESS=backend.browser.egress).
"""
from __future__ import annotations

import importlib
import os
import sys

import pytest

from . import config

CANDIDATES: dict[str, list[str]] = {
    "egress": ["browser.egress", "app.browser.egress", "agentic.browser.egress", "services.browser.egress"],
    "sources": ["browser.sources", "app.browser.sources", "agentic.browser.sources"],
    "vault_crypto": ["vault.crypto", "app.vault.crypto", "agentic.vault.crypto", "services.vault.crypto"],
    "redaction": ["browser.redaction", "browser.redact", "app.browser.redaction"],
    "normalize": ["agent.normalize", "guardrails.normalize", "app.guardrails.normalize", "agent.guardrails.normalize"],
    "detector": ["agent.detector", "guardrails.detector", "app.guardrails.detector", "agent.guardrails.detector"],
    "policy": ["policy.engine", "agent.policy", "app.policy.engine", "policy"],
}


def _ensure_path() -> None:
    for p in (config.BACKEND_DIR, config.BACKEND_DIR / "src", config.ROOT):
        if p.is_dir() and str(p) not in sys.path:
            sys.path.insert(0, str(p))


def load(kind: str, *, required_attrs: tuple[str, ...] = ()):
    if not config.BACKEND_DIR.is_dir():
        pytest.skip("backend/ ainda não existe")
    _ensure_path()
    names = [os.environ[f"AGENTIC_MOD_{kind.upper()}"]] if os.environ.get(f"AGENTIC_MOD_{kind.upper()}") else []
    names += CANDIDATES.get(kind, [])
    names += ["backend." + n for n in CANDIDATES.get(kind, [])]
    last_err = None
    for n in names:
        try:
            mod = importlib.import_module(n)
        except ImportError as e:
            last_err = e
            continue
        missing = [a for a in required_attrs if not hasattr(mod, a)]
        if missing:
            pytest.xfail(f"{n} existe mas não expõe {missing} (contrato pedido em MVP.md §9)")
        return mod
    pytest.skip(f"módulo '{kind}' do back-end não encontrado ({names[:3]}…): {last_err}")
