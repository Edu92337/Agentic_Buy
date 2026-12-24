"""Test hook: record every outbound LLM request payload (docs/MVP.md §9).

Enabled only when AGENTIC_TEST_CAPTURE=1 and AB_ENV != prod (Settings.capture_enabled). Records go to:
- the in-process list `CAPTURED` (use `snapshot()` / `clear()` from tests running in-process);
- a JSONL file (`AGENTIC_TEST_CAPTURE_FILE`, default backend/var/llm_capture.jsonl);
- api routes `GET/DELETE /_test/llm-captures` (404 when disabled).

Both the real Claude client and the scripted backend go through `record()` with the exact payload
that is (or, in scripted mode, would be) sent, so assertions hold for either mode.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from common.settings import VAR_DIR, get_settings

CAPTURED: list[dict[str, Any]] = []
_lock = threading.Lock()


def _file() -> Path:
    return Path(os.environ.get("AGENTIC_TEST_CAPTURE_FILE", str(VAR_DIR / "llm_capture.jsonl")))


def enabled() -> bool:
    return get_settings().capture_enabled


def record(kind: str, payload: dict[str, Any]) -> None:
    if not enabled():
        return
    entry = {"ts": int(time.time() * 1000), "kind": kind, "mode": get_settings().llm_mode,
             "payload": json.loads(json.dumps(payload, default=_default))}
    with _lock:
        CAPTURED.append(entry)
        path = _file()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _default(o: Any) -> Any:
    if hasattr(o, "model_dump"):
        return o.model_dump(mode="json")
    if isinstance(o, type):
        return o.__name__
    return str(o)


def snapshot() -> list[dict[str, Any]]:
    with _lock:
        return list(CAPTURED)


def clear() -> None:
    with _lock:
        CAPTURED.clear()
        path = _file()
        if path.exists():
            path.unlink()
