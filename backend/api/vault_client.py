"""api → vault calls (X-Svc-Auth signed). Responses carry only refs, masks and card metadata."""

from __future__ import annotations

from typing import Any

from common.settings import get_settings
from common.svcclient import ServiceError, SignedClient

_client: SignedClient | None = None


def client() -> SignedClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = SignedClient(s.vault_url, "api", s.svc_api_vault, timeout=90.0)
    return _client


async def put_address(uid: str, fields: dict[str, Any]) -> dict[str, Any]:
    return dict(await client().request("POST", f"/v1/users/{uid}/addresses", fields))


async def put_funding(uid: str, token: str) -> dict[str, Any]:
    return dict(await client().request("POST", f"/v1/users/{uid}/funding", {"token": token}))


async def summary(uid: str) -> dict[str, Any]:
    return dict(await client().request("GET", f"/v1/users/{uid}/summary"))


async def check_refs(uid: str, address_ref: str, funding_ref: str) -> dict[str, Any]:
    return dict(await client().request("POST", f"/v1/users/{uid}/refs/check",
                                       {"address_ref": address_ref, "funding_ref": funding_ref}))


async def execute_payment(uid: str, canonical: str, assertion: dict[str, Any], cdp_endpoint: str) -> dict[str, Any]:
    return dict(await client().request("POST", f"/v1/users/{uid}/payments/execute",
                                       {"intent_canonical": canonical, "assertion": assertion,
                                        "cdp_endpoint": cdp_endpoint}))


async def revoke(uid: str, card_id: str) -> dict[str, Any]:
    return dict(await client().request("POST", f"/v1/users/{uid}/cards/{card_id}/revoke", {}))


__all__ = ["ServiceError", "check_refs", "execute_payment", "put_address", "put_funding", "revoke", "summary"]
