"""Inter-service authentication (MVP replacement for mTLS) — docs/MVP.md §3.

Header ``X-Svc-Auth: v1;caller=<name>;t=<unix>;n=<nonce>;s=<hex hmac>`` where
``s = HMAC-SHA256(secret, "v1\\n{caller}\\n{t}\\n{n}\\n{METHOD}\\n{path}\\n" + sha256(body))``.
Window is 60 s and nonces are remembered for the window to reject replays.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

HEADER = "X-Svc-Auth"
WINDOW_S = 60


class SvcAuthError(Exception):
    pass


def _mac(secret: str, caller: str, ts: int, nonce: str, method: str, path: str, body: bytes) -> str:
    msg = f"v1\n{caller}\n{ts}\n{nonce}\n{method.upper()}\n{path}\n{hashlib.sha256(body).hexdigest()}"
    return hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()


def sign(secret: str, caller: str, method: str, path: str, body: bytes, ts: int | None = None) -> str:
    if not secret:
        raise SvcAuthError("missing service secret")
    ts = int(time.time()) if ts is None else ts
    nonce = secrets.token_hex(12)
    return f"v1;caller={caller};t={ts};n={nonce};s={_mac(secret, caller, ts, nonce, method, path, body)}"


class NonceCache:
    def __init__(self) -> None:
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_and_add(self, nonce: str, now: float) -> bool:
        with self._lock:
            for k, exp in list(self._seen.items()):
                if exp < now:
                    del self._seen[k]
            if nonce in self._seen:
                return False
            self._seen[nonce] = now + WINDOW_S * 2
            return True


def verify(
    header: str | None,
    secrets_by_caller: dict[str, str],
    method: str,
    path: str,
    body: bytes,
    nonces: NonceCache,
    now: float | None = None,
) -> str:
    """Returns the authenticated caller name or raises SvcAuthError."""
    if not header:
        raise SvcAuthError("missing header")
    parts = header.split(";")
    if not parts or parts[0] != "v1":
        raise SvcAuthError("bad version")
    fields: dict[str, str] = {}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        fields[k] = v
    try:
        caller, ts, nonce, sig = fields["caller"], int(fields["t"]), fields["n"], fields["s"]
    except (KeyError, ValueError) as exc:
        raise SvcAuthError("malformed header") from exc
    secret = secrets_by_caller.get(caller)
    if not secret:
        raise SvcAuthError("unknown caller")
    now = time.time() if now is None else now
    if abs(now - ts) > WINDOW_S:
        raise SvcAuthError("stale timestamp")
    expected = _mac(secret, caller, ts, nonce, method, path, body)
    if not hmac.compare_digest(expected, sig):
        raise SvcAuthError("bad signature")
    if not nonces.check_and_add(nonce, now):
        raise SvcAuthError("replayed nonce")
    return caller
