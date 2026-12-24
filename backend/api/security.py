"""Cookie sessions, CSRF double-submit, origin check, rate limiting and structured errors."""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from api import repo
from common.settings import get_settings
from db.pool import DatabaseUnavailable

SESSION_COOKIE = "ab_session"
CSRF_COOKIE = "ab_csrf"
CSRF_HEADER = "X-CSRF-Token"
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
STEP_UP_WINDOW = timedelta(minutes=5)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status_code=status,
                        headers={"Cache-Control": "no-store"})


@dataclass
class Principal:
    user_id: str
    token: str
    last_webauthn_at: datetime | None

    def stepped_up(self) -> bool:
        return self.last_webauthn_at is not None and datetime.now(UTC) - self.last_webauthn_at < STEP_UP_WINDOW


def set_session_cookies(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(SESSION_COOKIE, token, max_age=int(repo.SESSION_TTL.total_seconds()), httponly=True,
                    secure=s.cookie_secure, samesite="strict", path="/")
    resp.set_cookie(CSRF_COOKIE, secrets.token_urlsafe(24), max_age=int(repo.SESSION_TTL.total_seconds()),
                    httponly=False, secure=s.cookie_secure, samesite="strict", path="/")


def clear_session_cookies(resp: Response) -> None:
    resp.delete_cookie(SESSION_COOKIE, path="/")


def current(request: Request) -> Principal:
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 100:
        raise ApiError(401, "unauthenticated", "Faça login para continuar.")
    row = repo.lookup_session(token)
    if row is None:
        raise ApiError(401, "unauthenticated", "Sessão expirada. Faça login novamente.")
    return Principal(user_id=str(row["user_id"]), token=token, last_webauthn_at=row["last_webauthn_at"])


def optional_principal(request: Request) -> Principal | None:
    try:
        return current(request)
    except ApiError:
        return None


class _Buckets:
    def __init__(self) -> None:
        self._b: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def take(self, key: str, rate_per_min: float, burst: float) -> bool:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._b.get(key, (burst, now))
            tokens = min(burst, tokens + (now - last) * rate_per_min / 60.0)
            if tokens < 1:
                self._b[key] = (tokens, now)
                return False
            self._b[key] = (tokens - 1, now)
            if len(self._b) > 50_000:
                self._b.clear()
            return True


BUCKETS = _Buckets()


def _limit_for(path: str) -> tuple[str, float, float]:
    if path.startswith("/auth/"):
        return "auth", 20, 10
    if path.startswith(("/chat/", "/approvals/")):
        return "agent", 30, 10
    return "default", 240, 60


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        s = get_settings()
        path = request.url.path
        ip = request.client.host if request.client else "unknown"
        group, rate, burst = _limit_for(path)
        sess = request.cookies.get(SESSION_COOKIE, "")
        if not BUCKETS.take(f"ip:{ip}:{group}", rate, burst) or (
                sess and not BUCKETS.take(f"s:{sess[:16]}:{group}", rate, burst)):
            return error_response(429, "rate_limited", "Muitas requisições. Aguarde um instante.")
        if request.method in MUTATING:
            origin = request.headers.get("origin")
            if origin and origin not in s.allowed_origins:
                return error_response(403, "bad_origin", "Origem não permitida.")
            cookie = request.cookies.get(CSRF_COOKIE, "")
            header = request.headers.get(CSRF_HEADER, "")
            if not cookie or not header or not hmac.compare_digest(cookie, header):
                return error_response(403, "csrf", "Token CSRF ausente ou inválido.")
            ctype = request.headers.get("content-type", "")
            if int(request.headers.get("content-length") or 0) > 64_000:
                return error_response(413, "too_large", "Requisição grande demais.")
            if request.headers.get("content-length", "0") not in {"0", ""} and "application/json" not in ctype:
                return error_response(415, "unsupported_media_type", "Use application/json.")
        try:
            resp = await call_next(request)
        except ApiError as exc:
            resp = error_response(exc.status, exc.code, exc.message)
        except DatabaseUnavailable:
            resp = error_response(503, "db_unavailable", "Banco de dados indisponível.")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        resp.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return resp


def require_step_up(p: Principal) -> None:
    if not p.stepped_up():
        raise ApiError(403, "step_up_required", "Confirme com sua passkey (últimos 5 minutos) para alterar políticas.")


def as_http(exc: HTTPException) -> dict[str, Any]:
    return {"error": str(exc.detail), "message": str(exc.detail)}
