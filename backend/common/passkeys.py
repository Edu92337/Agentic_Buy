"""WebAuthn assertion verification shared by api and vault (each verifies independently)."""

from __future__ import annotations

import json
from typing import Any

from webauthn import verify_authentication_response
from webauthn.helpers import base64url_to_bytes

from common.settings import get_settings


class AssertionError_(Exception):
    pass


def credential_id_of(assertion: dict[str, Any]) -> bytes:
    try:
        return base64url_to_bytes(str(assertion["rawId"]))
    except Exception as exc:
        raise AssertionError_("malformed assertion") from exc


def verify_assertion(assertion: dict[str, Any], challenge: bytes, public_key: bytes, sign_count: int) -> int:
    """Verify a WebAuthn assertion over `challenge` with user verification required.

    Returns the new sign count. Raises AssertionError_ on any failure.
    """
    s = get_settings()
    try:
        res = verify_authentication_response(
            credential=json.dumps(assertion),
            expected_challenge=challenge,
            expected_rp_id=s.rp_id,
            expected_origin=list(s.allowed_origins),
            credential_public_key=public_key,
            credential_current_sign_count=sign_count,
            require_user_verification=True,
        )
    except Exception as exc:
        raise AssertionError_("assertion verification failed") from exc
    return int(res.new_sign_count)
