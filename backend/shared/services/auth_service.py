"""
Auth Service
Shared authentication business logic for password hashing, token validation,
and credential checks used across Django and FastAPI.
"""

import os
import secrets
import hmac
import hashlib
import base64
import json
import time
from typing import Optional, Dict, Any, Tuple
from ..utils.validators import validate_password_strength, validate_email_format, validate_username_format

try:
    from django.contrib.auth.hashers import make_password, check_password
    HAS_DJANGO_HASHERS = True
except Exception:
    HAS_DJANGO_HASHERS = False


class AuthService:
    """Provides centralized authentication algorithms and token contracts."""

    @staticmethod
    def hash_password(plain_password: str) -> str:
        """Hashes a password using Django-compatible PBKDF2-SHA256."""
        if HAS_DJANGO_HASHERS:
            return make_password(plain_password)
        # Fallback pure-Python PBKDF2-SHA256 implementation matching Django format
        salt = secrets.token_hex(8)
        iterations = 720000
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), iterations)
        hash_b64 = base64.b64encode(dk).decode("ascii")
        return f"pbkdf2_sha256${iterations}${salt}${hash_b64}"

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verifies a plain password against its hashed representation."""
        if not plain_password or not hashed_password:
            return False
        if HAS_DJANGO_HASHERS:
            try:
                return check_password(plain_password, hashed_password)
            except Exception:
                pass
        
        # Fallback manual PBKDF2 check
        parts = hashed_password.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            algo, iter_str, salt, orig_hash = parts
            iterations = int(iter_str)
            dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), iterations)
            computed_b64 = base64.b64encode(dk).decode("ascii")
            return hmac.compare_digest(computed_b64, orig_hash)
        return False

    @staticmethod
    def generate_token(user_id: int, username: str, roles: list[str], expires_in_seconds: int = 86400) -> str:
        """
        Generates a signed URL-safe authentication token containing payload and HMAC signature.
        Acts as the unified authentication integration contract for FastAPI REST endpoints.
        """
        secret_key = os.getenv("DJANGO_SECRET_KEY", "mediconnect-foundation-default-secret-key").encode("utf-8")
        payload = {
            "sub": str(user_id),
            "username": username,
            "roles": roles,
            "exp": int(time.time()) + expires_in_seconds
        }
        raw_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
        sig = hmac.new(secret_key, b64_payload.encode("ascii"), hashlib.sha256).digest()
        b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
        return f"{b64_payload}.{b64_sig}"

    @staticmethod
    def decode_and_validate_token(token: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validates a token signature and expiration.
        Returns (is_valid, payload, error_message).
        """
        if not token or "." not in token:
            return False, None, "Malformed authentication token."

        parts = token.split(".")
        if len(parts) != 2:
            return False, None, "Invalid token structure."

        b64_payload, b64_sig = parts
        secret_key = os.getenv("DJANGO_SECRET_KEY", "mediconnect-foundation-default-secret-key").encode("utf-8")

        # Verify HMAC signature
        expected_sig = hmac.new(secret_key, b64_payload.encode("ascii"), hashlib.sha256).digest()
        expected_b64_sig = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")

        if not hmac.compare_digest(b64_sig, expected_b64_sig):
            return False, None, "Invalid token signature."

        # Decode payload
        try:
            padded_payload = b64_payload + "=" * (-len(b64_payload) % 4)
            payload_data = json.loads(base64.urlsafe_b64decode(padded_payload).decode("utf-8"))
        except Exception:
            return False, None, "Could not decode token claims."

        # Check expiration
        exp = payload_data.get("exp")
        if exp and time.time() > exp:
            return False, None, "Authentication token has expired."

        return True, payload_data, None

