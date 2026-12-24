"""Vault service on 127.0.0.1:8200. Accepts only X-Svc-Auth-signed calls from the api.

Holds user PII (addresses) and funding tokens with envelope encryption, verifies signed checkout
intents independently, asks the issuer for a single-use virtual card, and hands the card to the
injector in memory. Nothing returned from here contains PAN, CVC, CPF or a full address.
"""

from __future__ import annotations

import json
import time
from typing import Any
from uuid import UUID

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg.rows import DictRow
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from common.canonical import new_id
from common.logs import setup_logging
from common.passkeys import AssertionError_, credential_id_of, verify_assertion
from common.settings import get_settings
from common.svcauth import HEADER, NonceCache, SvcAuthError, verify
from db.pool import Database, DatabaseUnavailable
from injector.fill import InjectionRefused, inject
from policy.intent import parse_canonical
from vault import crypto
from vault.issuer_client import CardIssuer, SimIssuer
from vault.kms import Kms, LocalFileKms, load_index_key

log = setup_logging("vault")


class VaultCore:
    def __init__(self, db: Database, kms: Kms, index_key: bytes, issuer: CardIssuer) -> None:
        self.db = db
        self.kms = kms
        self.index_key = index_key
        self.issuer = issuer

    # ---------------------------------------------------------------- keys
    def _dek(self, conn: psycopg.Connection[DictRow], user_id: str) -> bytes:
        row = conn.execute("SELECT wrapped_dek FROM vault.user_keys WHERE user_id = %s", (user_id,)).fetchone()
        if row is None:
            dek = crypto.new_dek()
            conn.execute(
                "INSERT INTO vault.user_keys(user_id, wrapped_dek, kek_id) VALUES (%s, %s, %s)",
                (user_id, crypto.wrap_dek(self.kms, user_id, dek), self.kms.kek_id),
            )
            return dek
        return crypto.unwrap_dek(self.kms, user_id, bytes(row["wrapped_dek"]))

    def _put(self, conn: psycopg.Connection[DictRow], user_id: str, rtype: str, plaintext: dict[str, Any],
             index_value: str, label: str, masked: str, meta: dict[str, Any]) -> str:
        dek = self._dek(conn, user_id)
        bidx = crypto.blind_index(self.index_key, user_id, rtype, index_value)
        existing = conn.execute(
            "SELECT id FROM vault.records WHERE user_id=%s AND record_type=%s AND blind_index=%s",
            (user_id, rtype, bidx),
        ).fetchone()
        if existing:
            return str(existing["id"])
        rid = new_id(rtype, 9)
        nonce, ct = crypto.encrypt(dek, json.dumps(plaintext).encode(), crypto.record_aad(user_id, rtype, rid))
        conn.execute(
            "INSERT INTO vault.records(id, user_id, record_type, nonce, ciphertext, blind_index, label, masked, meta)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (rid, user_id, rtype, nonce, ct, bidx, label, masked, json.dumps(meta)),
        )
        return rid

    def _get(self, conn: psycopg.Connection[DictRow], user_id: str, rtype: str, rid: str) -> dict[str, Any] | None:
        row = conn.execute(
            "SELECT nonce, ciphertext, blind_index, label, masked, meta FROM vault.records"
            " WHERE id=%s AND record_type=%s",
            (rid, rtype),
        ).fetchone()
        if row is None:
            return None
        dek = self._dek(conn, user_id)
        pt = crypto.decrypt(dek, bytes(row["nonce"]), bytes(row["ciphertext"]),
                            crypto.record_aad(user_id, rtype, rid))
        return {"plaintext": json.loads(pt), "blind_index": bytes(row["blind_index"]),
                "label": row["label"], "masked": row["masked"], "meta": row["meta"]}


def address_index_value(a: dict[str, str]) -> str:
    return "|".join(a.get(k, "") for k in ("postal_code", "number", "street", "complement"))


def mask_address(a: dict[str, str]) -> str:
    street = a["street"]
    cep = a["postal_code"]
    return f"{street[:4]}••• , {a['city']}/{a['state']} · CEP {cep[:2]}•••-•••"


def parse_ref(ref: str, kind: str) -> str:
    prefix = f"vault://{kind}/"
    if not ref.startswith(prefix):
        raise HTTPException(400, "bad_ref")
    rid = ref[len(prefix):]
    if not rid or len(rid) > 40 or not all(c.isalnum() or c in "_-" for c in rid):
        raise HTTPException(400, "bad_ref")
    return rid


# ---------------------------------------------------------------- HTTP
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddressIn(_Strict):
    label: str = Field(min_length=1, max_length=40)
    recipient: str = Field(min_length=2, max_length=80)
    street: str = Field(min_length=2, max_length=120)
    number: str = Field(min_length=1, max_length=10)
    complement: str = Field(default="", max_length=60)
    district: str = Field(default="", max_length=60)
    city: str = Field(min_length=2, max_length=60)
    state: str = Field(pattern=r"^[A-Z]{2}$")
    postal_code: str = Field(pattern=r"^\d{5}-?\d{3}$")
    cpf: str = Field(default="", pattern=r"^(\d{3}\.?\d{3}\.?\d{3}-?\d{2})?$")


class FundingIn(_Strict):
    token: str = Field(pattern=r"^tok_test_[a-z]+$")


class RefsIn(_Strict):
    address_ref: str = Field(max_length=60)
    funding_ref: str = Field(max_length=60)


class ExecuteIn(_Strict):
    intent_canonical: str = Field(max_length=8000)
    assertion: dict[str, Any]
    cdp_endpoint: str = Field(max_length=40)


app = FastAPI(title="vault", docs_url=None, redoc_url=None, openapi_url=None)
NONCES = NonceCache()
_core: VaultCore | None = None


def core() -> VaultCore:
    global _core
    if _core is None:
        s = get_settings()
        _core = VaultCore(Database(s.vault_database_url, "vault"), LocalFileKms(), load_index_key(),
                          SimIssuer(s.issuer_url, s.svc_vault_issuer))
    return _core


async def _auth(request: Request) -> None:
    s = get_settings()
    try:
        verify(request.headers.get(HEADER), {"api": s.svc_api_vault} if s.svc_api_vault else {},
               request.method, request.url.path, await request.body(), NONCES)
    except SvcAuthError as exc:
        log.warning("svc auth rejected on %s: %s", request.url.path, exc)
        raise HTTPException(401, "unauthorized") from exc


def _uid(user_id: str) -> str:
    try:
        return str(UUID(user_id))
    except ValueError as exc:
        raise HTTPException(400, "bad_user") from exc


@app.exception_handler(HTTPException)
async def _http_exc(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": str(exc.detail), "message": str(exc.detail)}, status_code=exc.status_code)


@app.exception_handler(ValidationError)
async def _invalid(_: Request, exc: ValidationError) -> JSONResponse:
    return JSONResponse({"error": "invalid_request", "message": "Requisição inválida."}, status_code=400)


@app.exception_handler(DatabaseUnavailable)
async def _nodb(_: Request, exc: DatabaseUnavailable) -> JSONResponse:
    return JSONResponse({"error": "db_unavailable", "message": "Banco indisponível."}, status_code=503)


@app.exception_handler(Exception)
async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error: %s", type(exc).__name__)
    return JSONResponse({"error": "internal_error", "message": "Erro interno."}, status_code=500)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/users/{user_id}/addresses")
async def put_address(user_id: str, request: Request) -> dict[str, str]:
    await _auth(request)
    uid = _uid(user_id)
    a = AddressIn.model_validate_json(await request.body())
    plain = a.model_dump()
    plain["postal_code"] = plain["postal_code"].replace("-", "")
    plain["cpf"] = "".join(ch for ch in plain["cpf"] if ch.isdigit())
    plain.pop("label")
    masked = mask_address(plain)
    c = core()
    with c.db.tx(uid) as conn:
        rid = c._put(conn, uid, "addr", plain, address_index_value(plain), a.label, masked, {})
    return {"ref": f"vault://addr/{rid}", "label": a.label, "masked": masked}


@app.post("/v1/users/{user_id}/funding")
async def put_funding(user_id: str, request: Request) -> dict[str, str]:
    await _auth(request)
    uid = _uid(user_id)
    f = FundingIn.model_validate_json(await request.body())
    c = core()
    info = await c.issuer.funding_info(f.token)
    label = f"{info.network} •••• {info.last4}"
    with c.db.tx(uid) as conn:
        rid = c._put(conn, uid, "card", {"funding_token": f.token}, f.token, label, label,
                     {"network": info.network, "last4": info.last4})
    return {"ref": f"vault://card/{rid}", "network": info.network, "last4": info.last4, "label": label}


@app.get("/v1/users/{user_id}/summary")
async def summary(user_id: str, request: Request) -> dict[str, Any]:
    await _auth(request)
    uid = _uid(user_id)
    with core().db.tx(uid) as conn:
        rows = conn.execute(
            "SELECT id, record_type, label, masked, meta, created_at FROM vault.records ORDER BY created_at"
        ).fetchall()
        issued = conn.execute("SELECT count(*) AS n FROM vault.issued_cards").fetchone()
    addresses = [{"ref": f"vault://addr/{r['id']}", "label": r["label"], "masked": r["masked"]}
                 for r in rows if r["record_type"] == "addr"]
    cards = [{"ref": f"vault://card/{r['id']}", "label": r["label"], "network": r["meta"].get("network"),
              "last4": r["meta"].get("last4")} for r in rows if r["record_type"] == "card"]
    return {"addresses": addresses, "funding": cards, "virtual_cards_issued": int(issued["n"]) if issued else 0}


@app.post("/v1/users/{user_id}/refs/check")
async def check_refs(user_id: str, request: Request) -> dict[str, Any]:
    """Policy helper: do these refs belong to the user, and does the address still match its blind index?"""
    await _auth(request)
    uid = _uid(user_id)
    r = RefsIn.model_validate_json(await request.body())
    c = core()
    out: dict[str, Any] = {"address_ok": False, "funding_ok": False}
    with c.db.tx(uid) as conn:
        addr = c._get(conn, uid, "addr", parse_ref(r.address_ref, "addr"))
        if addr is not None:
            expect = crypto.blind_index(c.index_key, uid, "addr", address_index_value(addr["plaintext"]))
            out.update(address_ok=expect == addr["blind_index"], address_label=addr["label"],
                       address_masked=addr["masked"])
        fund = c._get(conn, uid, "card", parse_ref(r.funding_ref, "card"))
        if fund is not None:
            out.update(funding_ok=True, funding_network=fund["meta"].get("network"),
                       funding_last4=fund["meta"].get("last4"))
    return out


@app.post("/v1/users/{user_id}/payments/execute")
async def execute_payment(user_id: str, request: Request) -> dict[str, Any]:
    """Verify the signed intent, issue a locked single-use card and inject it. Returns no card data."""
    await _auth(request)
    uid = _uid(user_id)
    body = ExecuteIn.model_validate_json(await request.body())
    try:
        intent = parse_canonical(body.intent_canonical)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(400, "bad_intent") from exc
    if intent.user_id != uid:
        raise HTTPException(403, "intent_user_mismatch")
    if time.time() > intent.expires_at:
        raise HTTPException(409, "intent_expired")
    if intent.card_policy.merchant_lock != intent.domain or intent.card_policy.amount_limit_cents != intent.total_cents:
        raise HTTPException(400, "bad_card_policy")
    intent_hash = intent.hash()
    c = core()
    with c.db.tx(uid) as conn:
        row = conn.execute(
            "SELECT intent_hash, canonical, status FROM checkout_intents WHERE id=%s", (intent.intent_id,)
        ).fetchone()
        if row is None or row["intent_hash"] != intent_hash or row["canonical"] != body.intent_canonical:
            raise HTTPException(409, "intent_mismatch")
        if row["status"] != "approved":
            raise HTTPException(409, "intent_not_approved")
        try:
            cred_id = credential_id_of(body.assertion)
        except AssertionError_ as exc:
            raise HTTPException(400, "bad_assertion") from exc
        cred = conn.execute(
            "SELECT public_key, sign_count FROM webauthn_credentials WHERE id=%s", (cred_id,)
        ).fetchone()
        if cred is None:
            raise HTTPException(403, "unknown_credential")
        try:
            verify_assertion(body.assertion, bytes.fromhex(intent_hash), bytes(cred["public_key"]),
                             int(cred["sign_count"]))
        except AssertionError_ as exc:
            raise HTTPException(403, "assertion_invalid") from exc
        try:
            conn.execute("INSERT INTO vault.used_intents(intent_hash, user_id) VALUES (%s, %s)", (intent_hash, uid))
        except psycopg.errors.UniqueViolation as exc:
            raise HTTPException(409, "intent_already_used") from exc
        fund = c._get(conn, uid, "card", parse_ref(intent.funding_ref, "card"))
        addr = c._get(conn, uid, "addr", parse_ref(intent.address_ref, "addr"))
        if fund is None or addr is None:
            raise HTTPException(409, "ref_not_found")
        funding_token = str(fund["plaintext"]["funding_token"])
        address = {k: str(v) for k, v in addr["plaintext"].items()}

    card = await c.issuer.issue(funding_token=funding_token, merchant_lock=intent.domain,
                                amount_limit_cents=intent.total_cents, ttl_s=intent.card_policy.ttl_s,
                                intent_hash=intent_hash)
    with c.db.tx(uid) as conn:
        conn.execute("INSERT INTO vault.issued_cards(card_id, user_id, intent_hash, network, last4)"
                     " VALUES (%s,%s,%s,%s,%s)", (card.card_id, uid, intent_hash, card.network, card.last4))
    meta = {"card_id": card.card_id, "network": card.network, "last4": card.last4}
    try:
        res = await inject(body.cdp_endpoint, intent.origin, card, address)
    except InjectionRefused as exc:
        await c.issuer.revoke(meta["card_id"])
        log.warning("injection refused (%s); card %s revoked", exc.code, meta["card_id"])
        return {"ok": False, "error": exc.code, "card": meta, "revoked": True}
    except Exception as exc:
        await c.issuer.revoke(meta["card_id"])
        log.error("injection failed (%s); card %s revoked", type(exc).__name__, meta["card_id"])
        return {"ok": False, "error": "injection_failed", "card": meta, "revoked": True}
    finally:
        del card  # drop the only reference to the PAN as early as possible
        address.clear()
    return {"ok": True, "card": meta, "filled": res.filled}


@app.post("/v1/users/{user_id}/cards/{card_id}/revoke")
async def revoke_card(user_id: str, card_id: str, request: Request) -> dict[str, str]:
    await _auth(request)
    uid = _uid(user_id)
    c = core()
    with c.db.tx(uid) as conn:
        owned = conn.execute("SELECT 1 FROM vault.issued_cards WHERE card_id=%s", (card_id,)).fetchone()
    if not owned:
        raise HTTPException(404, "card_not_found")
    status = await c.issuer.revoke(card_id)
    return {"card_id": card_id, "status": status}
