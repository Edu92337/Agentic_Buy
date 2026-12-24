"""Small signed HTTP client for inter-service calls (X-Svc-Auth)."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

import httpx

from common.svcauth import HEADER, sign


class ServiceError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code


class SignedClient:
    def __init__(self, base_url: str, caller: str, secret: str, timeout: float = 60.0) -> None:
        self._base = base_url.rstrip("/")
        self._caller = caller
        self._secret = secret
        self._client = httpx.AsyncClient(timeout=timeout)

    async def request(self, method: str, path: str, payload: Any | None = None) -> Any:
        body = b"" if payload is None else json.dumps(payload, separators=(",", ":")).encode()
        url = self._base + path
        headers = {HEADER: sign(self._secret, self._caller, method, urlsplit(url).path, body)}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        resp = await self._client.request(method, url, content=body, headers=headers)
        if resp.status_code >= 400:
            try:
                code = str(resp.json().get("error", "error"))
            except ValueError:
                code = "error"
            raise ServiceError(resp.status_code, code)
        return resp.json()

    async def aclose(self) -> None:
        await self._client.aclose()
