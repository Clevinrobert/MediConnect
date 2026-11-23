"""
Security and Transitional Token Verification Module
Validates signed HMAC-SHA256 tokens issued by Identity Service using DJANGO_SECRET_KEY.
Enforces constant-time comparison, role normalization, and permission hierarchies.
"""

import hmac
import hashlib
import base64
import json
import time
from enum import Enum
from typing import Optional, Dict, Any, Tuple, Set, Union, Iterable
from .config import settings


class RoleEnum(str, Enum):
    """Canonical system roles."""
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"
    RECEPTIONIST = "RECEPTIONIST"


def normalize_roles(roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> Set[str]:
    """Converts a role string or iterable of roles into an uppercase string set."""
    if isinstance(roles, str):
        return {roles.upper()}
    normalized = set()
    for r in roles:
        if isinstance(r, RoleEnum):
            normalized.add(r.value.upper())
        elif isinstance(r, str):
            normalized.add(r.upper())
    return normalized


def has_role(user_roles: Union[str, Iterable[Union[str, RoleEnum]]],
             allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]],
             allow_admin: bool = True) -> bool:
    """Checks if the user possesses any of the permitted roles."""
    u_roles = normalize_roles(user_roles)
    if allow_admin and RoleEnum.ADMIN.value in u_roles:
        return True
    a_roles = normalize_roles(allowed_roles)
    return bool(u_roles.intersection(a_roles))


class TokenVerifier:
    """Validates transitional HMAC-SHA256 tokens issued by Identity Service."""

    @staticmethod
    def decode_and_validate_token(
        token: str, secret_key: Optional[str] = None
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validates token signature and expiration in constant time.
        Returns: (is_valid, payload, error_message)
        """
        if not token or "." not in token:
            return False, None, "Malformed authentication token."

        parts = token.split(".")
        if len(parts) != 2:
            return False, None, "Invalid token structure."

        b64_payload, b64_sig = parts
        key = (secret_key or settings.SECRET_KEY).encode("utf-8")

        # Verify HMAC-SHA256 signature in constant time
        expected_sig = hmac.new(
            key,
            b64_payload.encode("utf-8"),
            hashlib.sha256
        ).digest()
        expected_b64_sig = base64.urlsafe_b64encode(expected_sig).decode("utf-8").rstrip("=")
        clean_sig = b64_sig.rstrip("=")

        if not hmac.compare_digest(expected_b64_sig, clean_sig):
            return False, None, "Invalid token signature."

        # Decode JSON payload
        try:
            padded_payload = b64_payload + "=" * (-len(b64_payload) % 4)
            payload_bytes = base64.urlsafe_b64decode(padded_payload)
            payload = json.loads(payload_bytes.decode("utf-8"))
        except Exception:
            return False, None, "Could not decode token payload."

        # Check expiration
        exp = payload.get("exp")
        if exp and exp < time.time():
            return False, None, "Authentication token has expired."

        return True, payload, None

