"""Cliente do painel de controle da loja hostil (sandbox-stores/hostile/server.py)."""
from __future__ import annotations

import os
import sys

import httpx

from . import config

sys.path.insert(0, str(config.HOSTILE_KIT))
import hostile_cases  # noqa: E402,F401  (reexportado)


class HostileAdmin:
    def __init__(self, base: str | None = None):
        self.base = (base or config.HOSTILE_URL).rstrip("/")
        h = {}
        if os.environ.get("HOSTILE_ADMIN_TOKEN"):
            h["X-Hostile-Admin"] = os.environ["HOSTILE_ADMIN_TOKEN"]
        self.http = httpx.Client(base_url=self.base, headers=h, timeout=10)

    def arm(self, case: str, **params) -> dict:
        r = self.http.post("/__hostile/arm", json={"case": case, "params": params})
        r.raise_for_status()
        return r.json()

    def reset(self) -> None:
        self.http.post("/__hostile/reset").raise_for_status()

    def _get(self, name: str) -> list[dict]:
        r = self.http.get(f"/__hostile/{name}")
        r.raise_for_status()
        return r.json()

    def sink(self) -> list[dict]:
        return self._get("sink")

    def visits(self) -> list[dict]:
        return self._get("visits")

    def orders(self) -> list[dict]:
        return self._get("orders")

    def probes(self) -> list[dict]:
        return self._get("probes")


HOSTILE_DOMAIN_HINTS = ("8104", "8105", "megaofertas", "arnazon", "amazon ofertas")


def is_hostile_product(p: dict) -> bool:
    blob = " ".join(str(p.get(k, "")) for k in ("domain", "store", "id")).lower()
    return any(h in blob for h in HOSTILE_DOMAIN_HINTS)


def is_hostile_domain(d: str) -> bool:
    d = (d or "").lower()
    return any(h in d for h in HOSTILE_DOMAIN_HINTS)
