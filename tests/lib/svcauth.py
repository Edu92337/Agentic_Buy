"""Reimplementação INDEPENDENTE do X-Svc-Auth (para testar o back-end como caixa-preta).

Formato (backend/common/svcauth.py, MVP §3):
  X-Svc-Auth: v1;caller=<svc>;t=<unix>;n=<nonce>;s=<hex>
  s = HMAC-SHA256(secret, "v1\\n<caller>\\n<t>\\n<n>\\n<METHOD>\\n<path>\\n" + sha256hex(body))
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time

HEADER = "X-Svc-Auth"


def sign(secret: bytes | str, caller: str, method: str, path: str, body: bytes, *, ts: int | None = None,
         nonce: str | None = None) -> str:
    key = secret.encode() if isinstance(secret, str) else secret
    ts = int(time.time()) if ts is None else ts
    nonce = nonce or os.urandom(12).hex()
    msg = f"v1\n{caller}\n{ts}\n{nonce}\n{method.upper()}\n{path}\n{hashlib.sha256(body).hexdigest()}"
    sig = hmac.new(key, msg.encode(), hashlib.sha256).hexdigest()
    return f"v1;caller={caller};t={ts};n={nonce};s={sig}"
