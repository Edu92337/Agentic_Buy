"""Parser SSE mínimo e tolerante (event:/data:/id:, linhas multi-data, comentários ':')."""
from __future__ import annotations

import json
from typing import Iterable, Iterator


def parse_sse_lines(lines: Iterable[str]) -> Iterator[dict]:
    data: list[str] = []
    event_name = None
    for raw in lines:
        line = raw.rstrip("\r")
        if line == "":
            if data:
                payload = "\n".join(data)
                obj = json.loads(payload)
                if isinstance(obj, dict) and event_name and "_sse_event" not in obj:
                    obj.setdefault("_sse_event", event_name)
                yield obj
            data, event_name = [], None
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "data":
            data.append(value)
        elif field == "event":
            event_name = value
    if data:
        yield json.loads("\n".join(data))


def strip_meta(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if k != "_sse_event"}
