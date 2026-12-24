"""Runtime configuration.

Values come from the process environment, then `backend/.env`, then `backend/.secrets/*.env`
(generated, 0600, gitignored). Secrets are never logged; `Settings.__repr__` hides them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
SECRETS_DIR = BACKEND_DIR / ".secrets"
CONTRACTS_DIR = REPO_DIR / "contracts"
SANDBOX_DIR = REPO_DIR / "sandbox-stores"
VAR_DIR = BACKEND_DIR / "var"


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        out[key.strip()] = value
    return out


def _load_env() -> dict[str, str]:
    merged: dict[str, str] = {}
    if SECRETS_DIR.is_dir():
        for f in sorted(SECRETS_DIR.glob("*.env")):
            merged.update(_parse_env_file(f))
    merged.update(_parse_env_file(BACKEND_DIR / ".env"))
    merged.update({k: v for k, v in os.environ.items()})
    return merged


def _flag(v: str | None) -> bool:
    return (v or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    env: str = "dev"
    llm_mode: str = "scripted"
    test_capture: bool = False
    database_url: str = ""
    vault_database_url: str = ""
    database_admin_url: str = ""
    rp_id: str = "localhost"
    rp_name: str = "Agentic Buy"
    webauthn_origin: str = "http://localhost:3000"
    extra_origins: tuple[str, ...] = ()
    real_sources: bool = True
    api_port: int = 8000
    vault_url: str = "http://127.0.0.1:8200"
    issuer_url: str = "http://127.0.0.1:8300"
    orchestrator_model: str = "claude-opus-5-5"
    quarantine_model: str = "claude-haiku-5-5"
    scout_model: str = "claude-haiku-5-5"
    web_search: bool = False
    web_search_daily: int = 20
    orchestrator_effort: str = "medium"
    canary: str = field(default="", repr=False)
    svc_api_vault: str = field(default="", repr=False)
    svc_vault_issuer: str = field(default="", repr=False)
    svc_store_issuer: str = field(default="", repr=False)
    max_steps_per_turn: int = 12
    max_pages_per_session: int = 60
    max_output_tokens_per_session: int = 200_000
    max_checkout_attempts: int = 3
    intent_ttl_s: int = 300

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"

    @property
    def cookie_secure(self) -> bool:
        # Secure cookies everywhere except plain-http localhost development.
        return self.is_prod or not self.webauthn_origin.startswith("http://localhost")

    @property
    def capture_enabled(self) -> bool:
        # The capture hook can never be active in production, whatever the env says.
        return self.test_capture and not self.is_prod

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        return (self.webauthn_origin, *self.extra_origins)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    e = _load_env()
    env = e.get("AB_ENV", "dev")
    if env not in {"dev", "test", "prod"}:
        raise RuntimeError("AB_ENV must be dev, test or prod")
    s = Settings(
        env=env,
        llm_mode=e.get("AGENTIC_LLM", "scripted"),
        test_capture=_flag(e.get("AGENTIC_TEST_CAPTURE")),
        database_url=e.get("DATABASE_URL", ""),
        vault_database_url=e.get("VAULT_DATABASE_URL", ""),
        database_admin_url=e.get("DATABASE_ADMIN_URL", ""),
        rp_id=e.get("WEBAUTHN_RP_ID", "localhost"),
        rp_name=e.get("WEBAUTHN_RP_NAME", "Agentic Buy"),
        webauthn_origin=e.get("WEBAUTHN_ORIGIN", "http://localhost:3000"),
        extra_origins=tuple(o for o in e.get("WEBAUTHN_EXTRA_ORIGINS", "").split(",") if o),
        real_sources=_flag(e.get("AB_REAL_SOURCES", "1")),
        vault_url=e.get("VAULT_URL", "http://127.0.0.1:8200"),
        issuer_url=e.get("ISSUER_URL", "http://127.0.0.1:8300"),
        orchestrator_model=e.get("AB_ORCHESTRATOR_MODEL", "claude-opus-5-5"),
        quarantine_model=e.get("AB_QUARANTINE_MODEL", "claude-haiku-5-5"),
        scout_model=e.get("AB_SCOUT_MODEL", "claude-haiku-5-5"),
        web_search=_flag(e.get("AB_WEB_SEARCH", "0")),
        web_search_daily=int(e.get("AB_WEB_SEARCH_DAILY", "20")),
        orchestrator_effort=e.get("AB_ORCHESTRATOR_EFFORT", "medium"),
        canary=e.get("AB_CANARY", ""),
        svc_api_vault=e.get("SVC_SECRET_API_VAULT", ""),
        svc_vault_issuer=e.get("SVC_SECRET_VAULT_ISSUER", ""),
        svc_store_issuer=e.get("SVC_SECRET_STORE_ISSUER", ""),
    )
    if s.llm_mode not in {"scripted", "claude"}:
        raise RuntimeError("AGENTIC_LLM must be 'scripted' or 'claude'")
    if s.is_prod and s.test_capture:
        raise RuntimeError("AGENTIC_TEST_CAPTURE cannot be enabled when AB_ENV=prod")
    return s
