"""Security utilities for Billing Service: Pure-Python JWT decoding and service keys."""

import base64
import hashlib
import hmac
import json
import time
from typing import Optional, Dict, Any
from fastapi import HTTPException, status
from fastapi.security import HTTPBearer
from app.core.config import settings
from app.core.logging import logger

security_scheme = HTTPBearer(auto_error=False)


def decode_jwt_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT bearer token using pure-python HMAC-SHA256."""
    if not token or not isinstance(token, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid token string",
            headers={"WWW-Authenticate": "Bearer"},
        )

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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token structure",
            headers={"WWW-Authenticate": "Bearer"},
        )

    key = settings.JWT_SECRET_KEY.encode("utf-8")
    expected_sig = hmac.new(key, signing_input, hashlib.sha256).digest()
    actual_sig_b64 = b64_sig + "=" * (-len(b64_sig) % 4)

    try:
        actual_sig = base64.urlsafe_b64decode(actual_sig_b64.encode("ascii"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid base64 encoding in token signature",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token signature",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload_b64 = b64_payload + "=" * (-len(b64_payload) % 4)
    try:
        raw_json = base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8")
        payload = json.loads(raw_json)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid base64 or JSON in token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    exp = payload.get("exp")
    if exp is not None:
        try:
            exp_ts = int(exp)
            if exp_ts < int(time.time()):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has expired",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid expiration timestamp in token",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return payload


def create_token(payload: Dict[str, Any], secret_key: Optional[str] = None) -> str:
    """Helper to generate HMAC-SHA256 JWT tokens."""
    key = (secret_key or settings.JWT_SECRET_KEY).encode("utf-8")
    header = {"alg": "HS256", "typ": "JWT"}
    b64_header = base64.urlsafe_b64encode(json.dumps(header).encode("utf-8")).decode("ascii").rstrip("=")
    b64_payload = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    signing_input = f"{b64_header}.{b64_payload}".encode("ascii")
    sig = hmac.new(key, signing_input, hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b64_header}.{b64_payload}.{b64_sig}"


def verify_internal_service_key(key: Optional[str]) -> bool:
    """Validate internal service-to-service key."""
    if not key or not hmac.compare_digest(key, settings.INTERNAL_SERVICE_KEY):
        return False
    return True
