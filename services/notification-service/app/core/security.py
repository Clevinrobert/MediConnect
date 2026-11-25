"""
Security, HMAC-SHA256 Token Verification, and Role Models for Notification Service.
Guarantees byte-for-byte token verification interoperability with Identity Service.
"""

import hmac
import hashlib
import base64
import json
import time
from enum import Enum
from typing import List, Optional, Tuple, Dict, Any
from pydantic import BaseModel, Field
from app.core.config import settings
from app.core.logging import logger
from app.core.exceptions import UnauthorizedException


class RoleEnum(str, Enum):
    """Canonical role definitions matching Identity Service."""
    DOCTOR = "DOCTOR"
    PATIENT = "PATIENT"
    RECEPTIONIST = "RECEPTIONIST"
    ADMIN = "ADMIN"


class AuthenticatedPrincipal(BaseModel):
    """Represents a verified caller with authenticated identity and assigned roles."""
    user_id: int
    username: str = ""
    roles: List[str] = Field(default_factory=list)

    @property
    def roles_set(self) -> set:
        return {r.upper() for r in self.roles}

    @property
    def role(self) -> str:
        return self.roles[0].lower() if self.roles else ""

    @property
    def is_doctor(self) -> bool:
        return RoleEnum.DOCTOR.value in self.roles_set

    @property
    def is_patient(self) -> bool:
        return RoleEnum.PATIENT.value in self.roles_set

    @property
    def is_admin(self) -> bool:
        return RoleEnum.ADMIN.value in self.roles_set or "ADMIN" in self.roles_set or "SUPERUSER" in self.roles_set

    @property
    def is_receptionist(self) -> bool:
        return RoleEnum.RECEPTIONIST.value in self.roles_set

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def get(self, item: str, default: Any = None) -> Any:
        return getattr(self, item, default)


class TokenVerifier:
    """Verifies Identity Service HMAC-SHA256 tokens."""

    @classmethod
    def decode_and_validate_token(
        cls,
        token: str,
        secret_key: Optional[str] = None
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validates token structure, signature, and expiration.
        Supports both 3-part standard JWT (<hdr>.<payload>.<sig>)
        and 2-part transitional tokens (<payload>.<sig>).
        Returns: (is_valid, payload_dict, error_message)
        """
        if not token or not isinstance(token, str):
            return False, None, "Missing or invalid token string."

        parts = token.strip().split(".")
        if len(parts) == 3:
            signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
            b64_payload = parts[1]
            b64_sig = parts[2]
        elif len(parts) == 2:
            signing_input = parts[0].encode("ascii")
            b64_payload = parts[0]
            b64_sig = parts[1]
        else:
            return False, None, "Malformed token structure."

        key = (secret_key or settings.SECRET_KEY).encode("utf-8")

        # 1. Verify cryptographic signature
        expected_sig = hmac.new(key, signing_input, hashlib.sha256).digest()
        actual_sig_b64 = b64_sig + "=" * (-len(b64_sig) % 4)

        try:
            actual_sig = base64.urlsafe_b64decode(actual_sig_b64.encode("ascii"))
        except Exception:
            return False, None, "Invalid base64 encoding in token signature."

        if not hmac.compare_digest(expected_sig, actual_sig):
            return False, None, "Invalid token signature."

        # 2. Decode payload JSON
        payload_b64 = b64_payload + "=" * (-len(b64_payload) % 4)
        try:
            raw_json = base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8")
            payload = json.loads(raw_json)
        except Exception:
            return False, None, "Invalid base64 or JSON in token payload."

        # 3. Check expiration
        exp = payload.get("exp")
        if exp is not None:
            try:
                exp_ts = int(exp)
                if exp_ts < int(time.time()):
                    return False, None, "Token has expired."
            except (ValueError, TypeError):
                return False, None, "Invalid expiration timestamp in token."

        return True, payload, None

    @classmethod
    def verify_access_token(cls, token: str, secret_key: Optional[str] = None) -> Dict[str, Any]:
        """Convenience method returning payload dict or raising UnauthorizedException."""
        is_valid, payload, error_msg = cls.decode_and_validate_token(token, secret_key)
        if not is_valid or not payload:
            raise UnauthorizedException(error_msg or "Invalid authentication token")
        return payload


def verify_internal_service_key(header_key: Optional[str]) -> bool:
    """Validates X-Internal-Service-Key using constant-time comparison."""
    if not header_key:
        return False
    expected = settings.internal_key
    return hmac.compare_digest(header_key, expected)
