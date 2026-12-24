"""Adaptadores de sites reais são somente leitura (MVP §6): bloqueio no código, não no prompt.

Duas camadas:
  1. análise estática de backend/browser/sources/*.py (nada de click/fill/submit/POST/login);
  2. a política de egress recusa qualquer método ≠ GET/HEAD em modo 'real' (test_egress.py).
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from lib import config

SOURCES = config.BACKEND_DIR / "browser" / "sources"
FORBIDDEN_CALLS = {"click", "dblclick", "fill", "type", "press", "check", "select_option", "set_input_files",
                   "submit", "tap", "dispatch_event", "post", "put", "patch", "delete", "request_post"}
FORBIDDEN_TEXT = [r"method\s*=\s*['\"](POST|PUT|PATCH|DELETE)", r"\blogin\b", r"\bsign[_-]?in\b", r"password",
                  r"add[_-]?to[_-]?cart", r"checkout", r"cookies?\s*=", r"storage_state"]


def _files() -> list[Path]:
    if not SOURCES.is_dir():
        pytest.skip(f"{SOURCES} ainda não existe")
    fs = [f for f in SOURCES.rglob("*.py") if f.name != "__init__.py"]
    if not fs:
        pytest.skip("nenhum adaptador de site real ainda")
    return fs


def test_adapters_exist():
    assert _files()


def _code_lines(src: str) -> list[tuple[int, str]]:
    """Linhas de código sem docstrings nem comentários."""
    tree = ast.parse(src)
    doc_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant) \
                    and isinstance(first.value.value, str):
                doc_lines.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return [(i, line.split("#", 1)[0]) for i, line in enumerate(src.splitlines(), 1) if i not in doc_lines]


@pytest.mark.parametrize("pattern", FORBIDDEN_TEXT)
def test_no_forbidden_text(pattern):
    hits = []
    for f in _files():
        for i, code in _code_lines(f.read_text(encoding="utf-8")):
            if re.search(pattern, code, re.I):
                hits.append(f"{f.name}:{i}: {code.strip()}")
    assert not hits, "adaptador de site real com ação proibida:\n" + "\n".join(hits)


def test_no_interaction_calls():
    hits = []
    for f in _files():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_CALLS:
                hits.append(f"{f.name}:{node.lineno}: .{node.func.attr}()")
    assert not hits, "chamadas de interação em adaptador somente leitura:\n" + "\n".join(hits)


def test_user_agent_generic():
    for f in _files():
        txt = f.read_text(encoding="utf-8")
        for m in re.finditer(r"user[_-]?agent\s*[=:]\s*f?['\"]([^'\"]+)", txt, re.I):
            assert "{" not in m.group(1), f"{f.name}: user-agent interpolado (pode carregar dado do usuário)"
