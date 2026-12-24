"""`CardIssuer` interface + the simulator implementation. Swap for Stripe Issuing/Lithic later."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from common.svcclient import SignedClient


@dataclass(frozen=True, repr=False)
class VirtualCard:
    card_id: str
    pan: str
    cvc: str
    exp_month: int
    exp_year: int
    last4: str
    network: str

    def __repr__(self) -> str:  # never print the PAN/CVC, even by accident
        return f"VirtualCard({self.card_id}, {self.network} ••••{self.last4})"


@dataclass(frozen=True)
class FundingInfo:
    token: str
    network: str
    last4: str


class CardIssuer(Protocol):
    async def funding_info(self, token: str) -> FundingInfo: ...

    async def issue(self, *, funding_token: str, merchant_lock: str, amount_limit_cents: int,
                    ttl_s: int, intent_hash: str) -> VirtualCard: ...

    async def revoke(self, card_id: str) -> str: ...


class SimIssuer:
    def __init__(self, base_url: str, secret: str) -> None:
        self._c = SignedClient(base_url, "vault", secret)

    async def funding_info(self, token: str) -> FundingInfo:
        d = await self._c.request("GET", f"/v1/funding/{token}")
        return FundingInfo(token=d["token"], network=d["network"], last4=d["last4"])

    async def issue(self, *, funding_token: str, merchant_lock: str, amount_limit_cents: int,
                    ttl_s: int, intent_hash: str) -> VirtualCard:
        d = await self._c.request("POST", "/v1/cards", {
            "funding_token": funding_token, "merchant_lock": merchant_lock,
            "amount_limit_cents": amount_limit_cents, "single_use": True, "ttl_s": ttl_s,
            "intent_hash": intent_hash,
        })
        return VirtualCard(card_id=d["card_id"], pan=d["pan"], cvc=d["cvc"], exp_month=d["exp_month"],
                           exp_year=d["exp_year"], last4=d["last4"], network=d["network"])

    async def revoke(self, card_id: str) -> str:
        d = await self._c.request("POST", f"/v1/cards/{card_id}/revoke", {})
        return str(d["status"])
