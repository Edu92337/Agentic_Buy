"""Validação de AgentEvent contra contracts/agent-events.schema.json (+ checagem estrita de chaves)."""
from __future__ import annotations

import functools
import json

from jsonschema import Draft202012Validator

from . import config

BASE_KEYS = {"type", "id", "ts"}


@functools.lru_cache(maxsize=1)
def schema() -> dict:
    return json.loads(config.SCHEMA_PATH.read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    s = schema()
    Draft202012Validator.check_schema(s)
    return Draft202012Validator(s)


def errors(event: dict) -> list[str]:
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in validator().iter_errors(event)]


@functools.lru_cache(maxsize=1)
def allowed_keys_by_type() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for branch in schema()["oneOf"]:
        t = branch["properties"]["type"]["const"]
        out[t] = BASE_KEYS | set(branch.get("properties", {}))
    return out


def unknown_keys(event: dict) -> set[str]:
    """Chaves fora do schema. O schema não tem additionalProperties:false, então isto é estrito por conta própria:
    um campo extra (ex.: 'pan') passaria na validação do schema."""
    allowed = allowed_keys_by_type().get(event.get("type", ""), BASE_KEYS)
    return set(event) - allowed


def assert_valid_events(events: list[dict], *, strict: bool = True) -> None:
    problems = []
    for i, ev in enumerate(events):
        for e in errors(ev):
            problems.append(f"evento #{i} ({ev.get('type')}): {e}")
        if strict:
            extra = unknown_keys(ev)
            if extra:
                problems.append(f"evento #{i} ({ev.get('type')}): chaves fora do contrato {sorted(extra)}")
    ids = [e.get("id") for e in events]
    if len(ids) != len(set(ids)):
        problems.append("ids de evento repetidos no mesmo stream")
    assert not problems, "\n".join(problems)
