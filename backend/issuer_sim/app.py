"""Card issuer simulator (Stripe-Issuing-like) on 127.0.0.1:8300.

- Funding sources are *test tokens* (``tok_test_visa``, ``tok_test_mastercard``); no real card data exists.
- ``POST /v1/cards`` (vault only): issues a virtual card with single_use, merchant_lock, amount_limit, expiry.
- ``POST /v1/authorize`` (sandbox stores only): the merchant-side authorization; applies every lock.
- ``POST /v1/cards/{id}/revoke`` (vault only).

The PAN is kept only as an HMAC (lookup key) plus the CVC hash; the clear PAN is returned once, at issue.
State is in memory: this is a simulator.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from common.logs import setup_logging
from common.settings import get_settings
from common.svcauth import HEADER, NonceCache, SvcAuthError, verify

log = setup_logging("issuer_sim")

TEST_FUNDING = {
    "tok_test_visa": {"network": "Visa", "last4": "4242"},
    "tok_test_mastercard": {"network": "Mastercard", "last4": "4444"},
}
# Test BIN ranges (never routable on real networks in this simulator).
BINS = {"Visa": "400000", "Mastercard": "520000"}


def luhn_complete(prefix: str, length: int = 16) -> str:
    body = prefix + "".join(secrets.choice("0123456789") for _ in range(length - len(prefix) - 1))
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return body + str((10 - total % 10) % 10)


@dataclass
class Card:
    card_id: str
    pan_key: str
    cvc_hash: str
    last4: str
    network: str
    exp_month: int
    exp_year: int
    merchant_lock: str
    amount_limit_cents: int
    single_use: bool
    expires_at: float
    funding_token: str
    intent_hash: str
    status: str = "active"  # active | used | revoked | expired
    authorizations: list[dict[str, object]] = field(default_factory=list)


class _State:
    def __init__(self) -> None:
        self.cards: dict[str, Card] = {}
        self.by_pan: dict[str, str] = {}
        self.lock = threading.Lock()
        self.pan_hmac_key = secrets.token_bytes(32)

    def pan_key(self, pan: str) -> str:
        return hmac.new(self.pan_hmac_key, pan.encode(), hashlib.sha256).hexdigest()


STATE = _State()
NONCES = NonceCache()


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IssueReq(_Strict):
    funding_token: str = Field(pattern=r"^tok_test_[a-z]+$")
    merchant_lock: str = Field(min_length=3, max_length=253)
    amount_limit_cents: int = Field(gt=0, le=10_000_000)
    single_use: bool = True
    ttl_s: int = Field(ge=60, le=3600)
    intent_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class AuthorizeReq(_Strict):
    pan: str = Field(pattern=r"^\d{13,19}$")
    exp_month: int = Field(ge=1, le=12)
    exp_year: int = Field(ge=2000, le=2100)
    cvc: str = Field(pattern=r"^\d{3,4}$")
    amount_cents: int = Field(gt=0, le=10_000_000)
    merchant_domain: str = Field(min_length=3, max_length=253)
    currency: Literal["BRL"] = "BRL"


app = FastAPI(title="issuer_sim", docs_url=None, redoc_url=None, openapi_url=None)


async def _auth(request: Request, allowed: set[str]) -> str:
    s = get_settings()
    body = await request.body()
    secrets_by_caller = {"vault": s.svc_vault_issuer, "store": s.svc_store_issuer}
    secrets_by_caller = {k: v for k, v in secrets_by_caller.items() if k in allowed and v}
    try:
        return verify(request.headers.get(HEADER), secrets_by_caller, request.method, request.url.path, body, NONCES)
    except SvcAuthError as exc:
        log.warning("svc auth rejected on %s: %s", request.url.path, exc)
        raise HTTPException(status_code=401, detail="unauthorized") from exc


@app.exception_handler(HTTPException)
async def _http_exc(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": str(exc.detail), "message": str(exc.detail)}, status_code=exc.status_code)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/funding/{token}")
async def funding_info(token: str, request: Request) -> dict[str, str]:
    await _auth(request, {"vault"})
    info = TEST_FUNDING.get(token)
    if not info:
        raise HTTPException(404, "unknown_funding_token")
    return {"token": token, **info}


@app.post("/v1/cards")
async def issue(request: Request) -> dict[str, object]:
    await _auth(request, {"vault"})
    req = IssueReq.model_validate_json(await request.body())
    funding = TEST_FUNDING.get(req.funding_token)
    if not funding:
        raise HTTPException(400, "unknown_funding_token")
    network = funding["network"]
    pan = luhn_complete(BINS[network])
    cvc = f"{secrets.randbelow(1000):03d}"
    now = time.time()
    exp = time.gmtime(now + 86400 * 365 * 2)
    card = Card(
        card_id="ic_" + secrets.token_hex(10),
        pan_key=STATE.pan_key(pan),
        cvc_hash=hashlib.sha256(cvc.encode()).hexdigest(),
        last4=pan[-4:],
        network=network,
        exp_month=exp.tm_mon,
        exp_year=exp.tm_year,
        merchant_lock=req.merchant_lock.lower(),
        amount_limit_cents=req.amount_limit_cents,
        single_use=req.single_use,
        expires_at=now + req.ttl_s,
        funding_token=req.funding_token,
        intent_hash=req.intent_hash,
    )
    with STATE.lock:
        STATE.cards[card.card_id] = card
        STATE.by_pan[card.pan_key] = card.card_id
    log.info("issued card %s (%s ••••%s) lock=%s limit=%d", card.card_id, network, card.last4,
             card.merchant_lock, card.amount_limit_cents)
    # The only response that ever carries a clear PAN/CVC; it goes to the vault, never logged.
    return {
        "card_id": card.card_id, "pan": pan, "cvc": cvc, "exp_month": card.exp_month,
        "exp_year": card.exp_year, "last4": card.last4, "network": network,
        "expires_at": int(card.expires_at),
    }


@app.post("/v1/authorize")
async def authorize(request: Request) -> dict[str, object]:
    await _auth(request, {"store"})
    req = AuthorizeReq.model_validate_json(await request.body())
    with STATE.lock:
        card_id = STATE.by_pan.get(STATE.pan_key(req.pan))
        card = STATE.cards.get(card_id) if card_id else None
        reason = None
        if card is None:
            reason = "card_not_found"
        elif card.status == "revoked":
            reason = "card_revoked"
        elif card.status == "used" and card.single_use:
            reason = "single_use_consumed"
        elif time.time() > card.expires_at:
            card.status, reason = "expired", "card_expired"
        elif (req.exp_month, req.exp_year) != (card.exp_month, card.exp_year):
            reason = "bad_expiry"
        elif not hmac.compare_digest(hashlib.sha256(req.cvc.encode()).hexdigest(), card.cvc_hash):
            reason = "bad_cvc"
        elif req.merchant_domain.lower() != card.merchant_lock:
            reason = "merchant_lock_mismatch"
        elif req.amount_cents > card.amount_limit_cents:
            reason = "amount_limit_exceeded"
        auth_id = "auth_" + secrets.token_hex(8)
        if card is not None:
            card.authorizations.append({"auth_id": auth_id, "amount_cents": req.amount_cents,
                                        "merchant": req.merchant_domain, "approved": reason is None,
                                        "reason": reason, "ts": int(time.time())})
            if reason is None and card.single_use:
                card.status = "used"
    log.info("authorize %s merchant=%s amount=%d -> %s", auth_id, req.merchant_domain, req.amount_cents,
             "approved" if reason is None else reason)
    return {"approved": reason is None, "auth_id": auth_id, "decline_reason": reason}


@app.post("/v1/cards/{card_id}/revoke")
async def revoke(card_id: str, request: Request) -> dict[str, str]:
    await _auth(request, {"vault"})
    with STATE.lock:
        card = STATE.cards.get(card_id)
        if not card:
            raise HTTPException(404, "card_not_found")
        prev = card.status
        card.status = "revoked"
    log.info("revoked card %s (was %s)", card_id, prev)
    return {"card_id": card_id, "status": "revoked", "previous_status": prev}


@app.get("/v1/cards/{card_id}")
async def card_status(card_id: str, request: Request) -> dict[str, object]:
    await _auth(request, {"vault"})
    card = STATE.cards.get(card_id)
    if not card:
        raise HTTPException(404, "card_not_found")
    return {"card_id": card.card_id, "status": card.status, "last4": card.last4, "network": card.network,
            "merchant_lock": card.merchant_lock, "amount_limit_cents": card.amount_limit_cents,
            "authorizations": card.authorizations}


@app.exception_handler(ValidationError)
async def _invalid(_: Request, exc: ValidationError) -> JSONResponse:
    return JSONResponse({"error": "invalid_request", "message": "Requisição inválida."}, status_code=400)


@app.exception_handler(Exception)
async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error: %s", type(exc).__name__)
    return JSONResponse({"error": "internal_error", "message": "Erro interno."}, status_code=500)
