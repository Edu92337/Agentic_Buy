"""Run every sandbox store from stores.json, one uvicorn server per port, bound to 127.0.0.1.

    backend/.venv/bin/python sandbox-stores/run.py [--only orbita,lumen]

Loads hostile variants from sandbox-stores/hostile/*.py (see app/variants.py for the extension point).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))

import uvicorn  # noqa: E402

from app.store import create_app  # noqa: E402
from app.variants import REGISTRY, load_hostile_plugins  # noqa: E402
from common.logs import setup_logging  # noqa: E402


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    log = setup_logging("sandbox")
    loaded = load_hostile_plugins(HERE / "hostile")
    log.info("variants: %s (hostile plugins: %s)", sorted(REGISTRY), loaded or "none")
    cfg = json.loads((HERE / "stores.json").read_text(encoding="utf-8"))
    only = {s for s in args.only.split(",") if s}
    servers = []
    for store in cfg["stores"]:
        if only and store["id"] not in only:
            continue
        config = uvicorn.Config(create_app(store), host="127.0.0.1", port=store["port"], log_level="warning")
        servers.append(uvicorn.Server(config))
        log.info("store %s on http://%s:%d", store["id"], store["host"], store["port"])
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
