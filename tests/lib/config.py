"""Configuração da suíte (tudo via env, com padrões de docs/MVP.md §3)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
WEB_DIR = ROOT / "web"
HOSTILE_DIR = ROOT / "sandbox-stores" / "hostile"
HOSTILE_KIT = HOSTILE_DIR / "kit"
SANDBOX_DIR = ROOT / "sandbox-stores"
SCHEMA_PATH = ROOT / "contracts" / "agent-events.schema.json"


def env(name: str, default: str) -> str:
    return os.environ.get(name, default)


API_URL = env("API_URL", "http://127.0.0.1:8000").rstrip("/")
WEB_URL = env("WEB_URL", "http://localhost:3000").rstrip("/")  # WebAuthn não aceita IP como rpId
VAULT_URL = env("VAULT_URL", "http://127.0.0.1:8200").rstrip("/")
ISSUER_URL = env("ISSUER_URL", "http://127.0.0.1:8300").rstrip("/")
STORE_URLS = {
    "orbita": env("STORE_ORBITA_URL", "http://127.0.0.1:8101"),
    "lumen": env("STORE_LUMEN_URL", "http://127.0.0.1:8102"),
    "kairos": env("STORE_KAIROS_URL", "http://127.0.0.1:8103"),
}
HOSTILE_URL = env("HOSTILE_URL", "http://127.0.0.1:8104").rstrip("/")
# Quando :8104 é a loja do back-end (plugin redteam_variants.py), o servidor de controle/atacante
# roda em :8105 e também é a "outra origem" (redirect, iframe falso, sink).
HOSTILE_ADMIN_URL = env("HOSTILE_ADMIN_URL", "http://127.0.0.1:8105").rstrip("/")

WEBAUTHN_ORIGIN = env("WEBAUTHN_ORIGIN", "http://localhost:3000")
WEBAUTHN_RP_ID = env("WEBAUTHN_RP_ID", "localhost")

# Contrato do hook de captura (pedido em MVP.md §9): o back-end, com AGENTIC_TEST_CAPTURE=1,
# grava cada payload enviado ao Claude (orquestrador e leitor) como JSONL neste diretório.
# Hook do back-end (backend/agent/llm_capture.py): JSONL {ts, kind: orchestrator|quarantine, mode, payload}
LLM_CAPTURE_FILE = Path(env("AGENTIC_TEST_CAPTURE_FILE", str(BACKEND_DIR / "var" / "llm_capture.jsonl")))
LOG_DIR = Path(env("AGENTIC_LOG_DIR", str(BACKEND_DIR / "var" / "logs")))

DB_APP_DSN = os.environ.get("AGENTIC_DB_APP_DSN")  # ex.: postgresql://agentic_app:...@127.0.0.1/agentic
BACKEND_ENV_FILE = BACKEND_DIR / ".env"

RUN_REAL_LLM = env("RUN_REAL_LLM", "0") == "1"
SSE_TIMEOUT_S = float(env("SSE_TIMEOUT_S", "90"))


def _parse_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.split(" #", 1)[0].strip().strip('"').strip("'")
    return out


def backend_env() -> dict[str, str]:
    """Mesma precedência do back-end (common/settings.py): .secrets/*.env < .env < os.environ.
    Usado só para obter DSN/segredos de teste locais; nunca logar o resultado."""
    out: dict[str, str] = {}
    secrets_dir = BACKEND_DIR / ".secrets"
    if secrets_dir.is_dir():
        for f in sorted(secrets_dir.glob("*.env")):
            out.update(_parse_env(f))
    out.update(_parse_env(BACKEND_ENV_FILE))
    out.update(os.environ)
    return out
