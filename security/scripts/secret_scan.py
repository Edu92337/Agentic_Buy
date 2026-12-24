#!/usr/bin/env python3
"""Varredura de segredos nos arquivos que IRIAM para o git (rastreados + não ignorados).

Usa gitleaks se estiver no PATH; senão, regex próprias. Também confere que segredos locais
(backend/.secrets, .env, *.bin) estão ignorados pelo git. Saída: lista de achados (sem imprimir o valor).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = {
    "anthropic_key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "gcp_key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "stripe_live": re.compile(r"\b(sk|rk)_live_[A-Za-z0-9]{16,}\b"),
    "private_key": re.compile(r"-----BEGIN (RSA |EC |OPENSSH |)PRIVATE KEY-----"),
    "slack_token": re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}\b"),
    "svc_secret_assignment": re.compile(r"(?i)\bSVC_SECRET_[A-Z_]+\s*=\s*['\"]?[A-Za-z0-9_\-]{16,}"),
    "db_url_with_password": re.compile(r"postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:(?!\.\.\.|<|\$\{)[^@\s]{6,}@"),
}
ALLOW_FILES = {"security/scripts/secret_scan.py"}
MUST_BE_IGNORED = ["backend/.secrets/kek.bin", "backend/.secrets/index_key.bin", "backend/.secrets/services.env",
                   "backend/.secrets/db.env", "backend/.env", "web/.env.local", "tests/.venv", "security/.venv"]


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def candidate_files() -> list[Path]:
    out = git("ls-files", "--cached", "--others", "--exclude-standard", "--", ".")
    files = []
    for line in out.stdout.splitlines():
        p = ROOT / line
        if any(part in {"node_modules", ".next", ".venv", ".local"} for part in p.parts):
            continue
        if p.is_file() and p.stat().st_size < 2_000_000:
            files.append(p)
    return files


def main() -> int:
    findings: list[str] = []
    if shutil.which("gitleaks"):
        r = subprocess.run(["gitleaks", "detect", "--no-git", "-s", str(ROOT), "--redact", "-v"],
                           capture_output=True, text=True)
        print(r.stdout[-4000:])
        if r.returncode not in (0,):
            findings.append("gitleaks reportou achados")
    for f in candidate_files():
        rel = str(f.relative_to(ROOT))
        if rel in ALLOW_FILES:
            continue
        if f.suffix in {".bin", ".pem", ".key"} or f.name in {".env"} or ".secrets" in f.parts:
            findings.append(f"{rel}: arquivo de segredo NÃO ignorado pelo git")
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, rx in PATTERNS.items():
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                findings.append(f"{rel}:{line}: {name}")
    for rel in MUST_BE_IGNORED:
        if (ROOT / rel).exists() and git("check-ignore", "-q", rel).returncode != 0:
            findings.append(f"{rel}: existe e não está no .gitignore")
    for x in findings:
        print("FINDING", x)
    print(f"secret_scan: {len(findings)} achado(s) em {len(candidate_files())} arquivos")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
