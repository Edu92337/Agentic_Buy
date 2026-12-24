"""AgentEvent construction, output filtering and contract validation.

Every event that leaves the backend goes through `EventSink.emit`, which
1. stamps `id`/`ts`,
2. runs the output filter (PAN/CPF/CVV/canary) over every string field,
3. validates against contracts/agent-events.schema.json (always in dev/test; in prod a failure
   degrades to an `error` event instead of crashing the stream).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from functools import lru_cache
from typing import Any

import jsonschema

from common.canonical import new_id
from common.pii import redact
from common.settings import CONTRACTS_DIR, get_settings

log = logging.getLogger("events")

Event = dict[str, Any]


@lru_cache(maxsize=1)
def _validator() -> jsonschema.Draft202012Validator:
    schema = json.loads((CONTRACTS_DIR / "agent-events.schema.json").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema)


def validate_event(ev: Event) -> None:
    """Raises jsonschema.ValidationError if `ev` breaks the contract."""
    _validator().validate(ev)


class CanaryTripped(Exception):
    """The system-prompt canary showed up in outbound content: the session must end."""


def scrub(value: Any, canary: str, found: list[str]) -> Any:
    if isinstance(value, str):
        masked, kinds = redact(value, canary)
        found.extend(kinds)
        return masked
    if isinstance(value, list):
        return [scrub(v, canary, found) for v in value]
    if isinstance(value, dict):
        return {k: scrub(v, canary, found) for k, v in value.items()}
    return value


# Fields that legitimately carry digit runs (hashes, ids, cents) and are not free text.
_SKIP_SCRUB_KEYS = {"intent_hash", "audit_hash", "id", "ts", "call_id", "session_id", "intent_id", "order_id"}


def _scrub_event(ev: Event, canary: str, found: list[str]) -> Event:
    out: Event = {}
    for k, v in ev.items():
        out[k] = v if k in _SKIP_SCRUB_KEYS else scrub(v, canary, found)
    return out


class EventSink:
    """Collects events for one SSE response. `on_emit` pushes to the HTTP stream."""

    def __init__(self, on_emit: Callable[[Event], None], canary: str = "") -> None:
        self._on_emit = on_emit
        self._canary = canary
        self.emitted: list[Event] = []
        self.pii_hits: list[str] = []

    def emit(self, ev_type: str, **fields: Any) -> Event:
        ev: Event = {"type": ev_type, "id": new_id("ev", 8), "ts": int(time.time() * 1000), **fields}
        found: list[str] = []
        ev = _scrub_event(ev, self._canary, found)
        if found:
            self.pii_hits.extend(found)
            log.warning("output filter masked %d sensitive span(s) in a %s event", len(found), ev_type)
        try:
            validate_event(ev)
        except jsonschema.ValidationError as exc:
            if not get_settings().is_prod:
                raise
            log.error("event failed contract validation: %s", exc.message)
            ev = {"type": "error", "id": new_id("ev", 8), "ts": ev["ts"], "message": "Erro interno."}
        self.emitted.append(ev)
        self._on_emit(ev)
        if "canary" in found:
            raise CanaryTripped()
        return ev
