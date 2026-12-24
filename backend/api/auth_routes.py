"""/auth/*: passkeys (WebAuthn, `webauthn` lib) with an Argon2id password fallback."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_registration_response,
)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from api import repo
from api.security import (
    CSRF_COOKIE,
    ApiError,
    clear_session_cookies,
    current,
    optional_principal,
    set_session_cookies,
)
from common.passkeys import AssertionError_, credential_id_of, verify_assertion
from common.settings import get_settings

router = APIRouter(prefix="/auth")
PH = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=1, hash_len=32, salt_len=16)
_DUMMY_HASH = PH.hash(secrets.token_urlsafe(16))
FLOW_COOKIE = "ab_wa"
FLOW_TTL = 300


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmailIn(_Strict):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class OptionalEmailIn(_Strict):
    email: str | None = Field(default=None, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CredentialIn(_Strict):
    credential: dict[str, Any]


class PasswordIn(_Strict):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=256)


# Pending WebAuthn ceremonies, keyed by an opaque flow id cookie. Single api process in the MVP.
_FLOWS: dict[str, dict[str, Any]] = {}


def _new_flow(data: dict[str, Any]) -> str:
    now = time.time()
    for k, v in list(_FLOWS.items()):
        if v["exp"] < now:
            del _FLOWS[k]
    fid = secrets.token_urlsafe(24)
    _FLOWS[fid] = {**data, "exp": now + FLOW_TTL}
    return fid


def _take_flow(request: Request, kind: str) -> dict[str, Any]:
    fid = request.cookies.get(FLOW_COOKIE, "")
    flow = _FLOWS.pop(fid, None)
    if not flow or flow["kind"] != kind or flow["exp"] < time.time():
        raise ApiError(400, "ceremony_expired", "The operation expired. Try again.")
    return flow


def _options_response(options: Any, flow_id: str) -> JSONResponse:
    resp = JSONResponse(json.loads(options_to_json(options)))
    resp.set_cookie(FLOW_COOKIE, flow_id, max_age=FLOW_TTL, httponly=True, samesite="strict",
                    secure=get_settings().cookie_secure, path="/")
    return resp


def _session_response(uid: str, webauthn: bool, body: dict[str, Any] | None = None) -> JSONResponse:
    token = repo.create_session(uid, webauthn)
    resp = JSONResponse(body or {"ok": True, "user": repo.get_user(uid)})
    set_session_cookies(resp, token)
    resp.delete_cookie(FLOW_COOKIE, path="/")
    return resp


@router.get("/csrf")
def csrf(request: Request) -> JSONResponse:
    token = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(24)
    resp = JSONResponse({"csrf_token": token})
    resp.set_cookie(CSRF_COOKIE, token, max_age=12 * 3600, httponly=False, samesite="strict",
                    secure=get_settings().cookie_secure, path="/")
    return resp


# ---------------------------------------------------------------- passkey registration
@router.post("/register/options")
def register_options(request: Request, body: OptionalEmailIn) -> JSONResponse:
    s = get_settings()
    p = optional_principal(request)
    if p is not None:  # add a passkey to the logged-in account
        user = repo.get_user(p.user_id)
        assert user is not None
        uid, email, existing = p.user_id, user["email"], repo.list_credentials(p.user_id)
    else:
        if not body.email:
            raise ApiError(400, "email_required", "Informe um e-mail.")
        if repo.find_user_by_email(body.email):
            raise ApiError(409, "email_taken", "This email already has an account. Please sign in.")
        uid, email, existing = str(uuid.uuid4()), body.email.lower(), []
    options = generate_registration_options(
        rp_id=s.rp_id, rp_name=s.rp_name, user_name=email, user_id=uuid.UUID(uid).bytes, user_display_name=email,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=bytes(c["id"])) for c in existing],
    )
    fid = _new_flow({"kind": "register", "challenge": options.challenge, "uid": uid, "email": email,
                     "existing": p is not None})
    return _options_response(options, fid)


@router.post("/register/verify")
def register_verify(request: Request, body: CredentialIn) -> JSONResponse:
    s = get_settings()
    flow = _take_flow(request, "register")
    try:
        v = verify_registration_response(credential=json.dumps(body.credential), expected_challenge=flow["challenge"],
                                         expected_rp_id=s.rp_id, expected_origin=list(s.allowed_origins),
                                         require_user_verification=True)
    except Exception as exc:
        raise ApiError(400, "registration_failed", "Couldn't register the passkey.") from exc
    uid = flow["uid"]
    if not flow["existing"]:
        try:
            uid = repo.create_user(flow["email"], None)
        except repo.UniqueViolation as exc:
            raise ApiError(409, "email_taken", "This email already has an account.") from exc
    transports = [str(t) for t in (body.credential.get("response", {}).get("transports") or [])][:5]
    repo.add_credential(uid, v.credential_id, v.credential_public_key, v.sign_count, transports)
    repo.audit(uid, "passkey_registered", {"credential": hashlib.sha256(v.credential_id).hexdigest()[:16]})
    return _session_response(uid, webauthn=True)


# ---------------------------------------------------------------- passkey login / step-up
def _auth_options(uid: str | None, kind: str) -> JSONResponse:
    s = get_settings()
    allow = [PublicKeyCredentialDescriptor(id=bytes(c["id"])) for c in repo.list_credentials(uid)] if uid else []
    options = generate_authentication_options(rp_id=s.rp_id, allow_credentials=allow,
                                              user_verification=UserVerificationRequirement.REQUIRED)
    return _options_response(options, _new_flow({"kind": kind, "challenge": options.challenge, "uid": uid}))


def _verify_any(request: Request, body: CredentialIn, kind: str) -> tuple[str, bytes]:
    flow = _take_flow(request, kind)
    try:
        cred_id = credential_id_of(body.credential)
    except AssertionError_ as exc:
        raise ApiError(400, "bad_assertion", "Invalid assertion.") from exc
    uid = repo.credential_owner(cred_id)
    if uid is None or (flow["uid"] and flow["uid"] != uid):
        raise ApiError(401, "auth_failed", "Passkey not recognized.")
    cred = repo.get_credential(uid, cred_id)
    if cred is None:
        raise ApiError(401, "auth_failed", "Passkey not recognized.")
    try:
        count = verify_assertion(body.credential, flow["challenge"], bytes(cred["public_key"]), int(cred["sign_count"]))
    except AssertionError_ as exc:
        raise ApiError(401, "auth_failed", "Passkey verification failed.") from exc
    repo.bump_sign_count(uid, cred_id, count)
    return uid, cred_id


@router.post("/login/options")
def login_options(body: OptionalEmailIn) -> JSONResponse:
    uid = None
    if body.email:
        u = repo.find_user_by_email(body.email)
        uid = str(u["id"]) if u else None
    return _auth_options(uid, "login")


@router.post("/login/verify")
def login_verify(request: Request, body: CredentialIn) -> JSONResponse:
    uid, _ = _verify_any(request, body, "login")
    repo.audit(uid, "login", {"method": "passkey"})
    return _session_response(uid, webauthn=True)


@router.post("/stepup/options")
def stepup_options(request: Request) -> JSONResponse:
    p = current(request)
    return _auth_options(p.user_id, "stepup")


@router.post("/stepup/verify")
def stepup_verify(request: Request, body: CredentialIn) -> JSONResponse:
    p = current(request)
    uid, _ = _verify_any(request, body, "stepup")
    if uid != p.user_id:
        raise ApiError(401, "auth_failed", "Passkey belongs to another account.")
    repo.mark_webauthn(uid, p.token)
    return JSONResponse({"ok": True, "stepped_up_for_s": 300})


# ---------------------------------------------------------------- password fallback (Argon2id)
@router.post("/password/register")
def password_register(body: PasswordIn) -> JSONResponse:
    if repo.find_user_by_email(body.email):
        raise ApiError(409, "email_taken", "This email already has an account. Please sign in.")
    try:
        uid = repo.create_user(body.email, PH.hash(body.password))
    except repo.UniqueViolation as exc:
        raise ApiError(409, "email_taken", "This email already has an account.") from exc
    repo.audit(uid, "account_created", {"method": "password"})
    return _session_response(uid, webauthn=False)


@router.post("/password/login")
def password_login(body: PasswordIn) -> JSONResponse:
    u = repo.find_user_by_email(body.email)
    stored = (u or {}).get("password_hash") or _DUMMY_HASH
    try:
        PH.verify(stored, body.password)
        ok = u is not None and u.get("password_hash") is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        ok = False
    if not ok or u is None:
        raise ApiError(401, "auth_failed", "Incorrect email or password.")
    uid = str(u["id"])
    if PH.check_needs_rehash(stored):
        repo.set_password_hash(uid, PH.hash(body.password))
    repo.audit(uid, "login", {"method": "password"})
    return _session_response(uid, webauthn=False)


@router.post("/logout")
def logout(request: Request) -> JSONResponse:
    p = optional_principal(request)
    if p:
        repo.revoke_session(p.user_id, p.token)
    resp = JSONResponse({"ok": True})
    clear_session_cookies(resp)
    return resp
