"""Backend unit tests. DB tests are marked `db` and skipped (with a reason) when Postgres is unreachable."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "sandbox-stores"))

os.environ.setdefault("AB_ENV", "test")
os.environ.setdefault("AGENTIC_LLM", "scripted")
os.environ.setdefault("AB_CANARY", "CANARY-testtoken0001")
os.environ.setdefault("SVC_SECRET_API_VAULT", "a" * 64)
os.environ.setdefault("SVC_SECRET_VAULT_ISSUER", "b" * 64)
os.environ.setdefault("SVC_SECRET_STORE_ISSUER", "c" * 64)
os.environ.setdefault("AB_REAL_SOURCES", "0")


def _db_reachable() -> tuple[bool, str]:
    from common.settings import get_settings

    url = get_settings().database_url
    if not url:
        return False, "DATABASE_URL not configured (run backend/scripts/db_setup.sh)"
    try:
        import psycopg

        with psycopg.connect(url, connect_timeout=3) as c:
            c.execute("SELECT 1")
        return True, ""
    except Exception as exc:
        return False, f"Postgres unreachable ({type(exc).__name__}); run backend/scripts/db_setup.sh"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    ok, why = _db_reachable()
    if ok:
        return
    skip = pytest.mark.skip(reason=why)
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)
