"""Canonical checkout intent: the exact object the user signs (WebAuthn challenge = SHA-256 of it).

Contains only references, masks and display data — never PAN/CVV/CPF/full address.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from common.canonical import canonical_hash, canonical_json


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class IntentItem(_Strict):
    sku: str = Field(max_length=64)
    title: str = Field(max_length=120)
    qty: int = Field(ge=1, le=10)
    unit_price_cents: int = Field(ge=0)


class CardPolicy(_Strict):
    single_use: Literal[True] = True
    merchant_lock: str
    amount_limit_cents: int = Field(gt=0)
    ttl_s: int = Field(ge=60, le=3600)


class CanonicalIntent(_Strict):
    v: Literal[1] = 1
    intent_id: str
    user_id: str
    session_id: str
    merchant: str
    domain: str
    origin: str
    item: IntentItem
    subtotal_cents: int = Field(ge=0)
    shipping_cents: int = Field(ge=0)
    total_cents: int = Field(gt=0)
    currency: Literal["BRL"] = "BRL"
    address_ref: str = Field(pattern=r"^vault://addr/[A-Za-z0-9_-]+$")
    funding_ref: str = Field(pattern=r"^vault://card/[A-Za-z0-9_-]+$")
    card_policy: CardPolicy
    created_at: int
    expires_at: int
    nonce: str

    def canonical(self) -> str:
        return canonical_json(self.model_dump(mode="json"))

    def hash(self) -> str:
        return canonical_hash(self.model_dump(mode="json"))


def parse_canonical(text: str) -> CanonicalIntent:
    intent = CanonicalIntent.model_validate_json(text)
    if intent.canonical() != text:
        raise ValueError("intent is not in canonical form")
    return intent
