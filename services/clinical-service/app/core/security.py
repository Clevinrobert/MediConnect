"""
Security and Authentication Interfaces for Clinical Service.
Validates HMAC-SHA256 tokens issued by Identity Service.
Enforces constant-time verification, role checking, and principal resolution.
"""

import base64
import hashlib
import hmac
import json
import time
from enum import Enum
from typing import Optional, Dict, Any, Tuple, List, Set, Union, Iterable
from pydantic import BaseModel
from fastapi import HTTPException, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .config import settings
from .logging import logger

security_scheme = HTTPBearer(auto_error=False)


class RoleEnum(str, Enum):
    """Canonical system roles."""
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"
    RECEPTIONIST = "RECEPTIONIST"


class AuthenticatedPrincipal(BaseModel):
    """Authenticated user context extracted from validated Identity Service token."""
    user_id: int
    username: str
    roles: List[str]

    @property
    def roles_set(self) -> Set[str]:
        return {r.upper() for r in self.roles}

    def has_role(self, role: Union[str, RoleEnum]) -> bool:
        role_val = role.value.upper() if isinstance(role, RoleEnum) else role.upper()
        return role_val in self.roles_set

    def has_any_role(self, roles: Iterable[Union[str, RoleEnum]]) -> bool:
        for r in roles:
            if self.has_role(r):
                return True
        return False


class TokenVerifier:
    """Validates transitional HMAC-SHA256 tokens issued by Identity Service."""

    @staticmethod
    def decode_and_validate_token(
        token: str, secret_key: Optional[str] = None
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validates token signature and expiration in constant time.
        Token format: <base64_payload>.<base64_signature>
        """
        if not token or "." not in token:
            return False, None, "Malformed authentication token."

        parts = token.split(".")
        if len(parts) != 2:
            return False, None, "Invalid token structure."

        b64_payload, b64_sig = parts
        key = (secret_key or settings.SECRET_KEY).encode("utf-8")

        # Constant-time HMAC-SHA256 signature verification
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
        if not exp or int(exp) < int(time.time()):
            return False, None, "Token has expired."

        return True, payload, None


def get_current_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_scheme),
) -> AuthenticatedPrincipal:
    """
    FastAPI dependency validating the Authorization Bearer token.
    Extracts AuthenticatedPrincipal.
    Doctor identification is derived solely from the authenticated token's user_id.
    Client-supplied parameters must NEVER override this authenticated identity.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(credentials.credentials)
    if not is_valid or not payload:
        logger.warning(f"Authentication failed: {error_msg}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id_raw = payload.get("sub")
    if not user_id_raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload missing subject identifier.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(user_id_raw)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid subject identifier in token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username = payload.get("username", "")
    roles = payload.get("roles", [])

    return AuthenticatedPrincipal(
        user_id=user_id,
        username=username,
        roles=roles if isinstance(roles, list) else [roles],
    )

