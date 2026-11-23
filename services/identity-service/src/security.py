"""
Security Utilities
Preserves exact PBKDF2-SHA256 password hashing and HMAC-SHA256 token contracts.
"""

import os
import re
import secrets
import hmac
import hashlib
import base64
import json
import time
from typing import Optional, Dict, Any, Tuple

try:
    from django.contrib.auth.hashers import make_password, check_password
    HAS_DJANGO_HASHERS = True
except Exception:
    HAS_DJANGO_HASHERS = False


class SecurityService:
    """Centralized cryptographic hashing, token contracts, and input validation."""

    # -------------------------------------------------------------------------
    # Password Hashing & Verification (PBKDF2-SHA256)
    # -------------------------------------------------------------------------
    @staticmethod
    def hash_password(plain_password: str, iterations: Optional[int] = None) -> str:
        """
        Hashes password using Django-compatible PBKDF2-SHA256.
        Produces format: pbkdf2_sha256$<iterations>$<salt>$<hash_b64>
        Enforces a unified production iteration policy whether Django is bootstrapped or fallback runs.
        """
        from .config import settings
        target_iterations = iterations or settings.PASSWORD_HASH_ITERATIONS

        if HAS_DJANGO_HASHERS:
            try:
                from django.contrib.auth.hashers import get_hasher
                hasher = get_hasher("pbkdf2_sha256")
                salt = hasher.salt()
                return hasher.encode(plain_password, salt, iterations=target_iterations)
            except Exception:
                pass

        # Fallback pure-Python PBKDF2-SHA256 matching Django's exact specification
        salt = secrets.token_hex(8)
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), target_iterations)
        hash_b64 = base64.b64encode(dk).decode("ascii")
        return f"pbkdf2_sha256${target_iterations}${salt}${hash_b64}"

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """
        Verifies plain password against hashed representation.
        Enforces constant-time comparison to prevent timing attacks.
        """
        if not plain_password or not hashed_password:
            return False

        if HAS_DJANGO_HASHERS:
            try:
                return check_password(plain_password, hashed_password)
            except Exception:
                pass

        # Manual PBKDF2-SHA256 constant-time verification
        parts = hashed_password.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            algo, iter_str, salt, orig_hash = parts
            try:
                iterations = int(iter_str)
            except ValueError:
                return False
            dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), iterations)
            computed_b64 = base64.b64encode(dk).decode("ascii")
            return hmac.compare_digest(computed_b64, orig_hash)

        return False

    # -------------------------------------------------------------------------
    # Authentication Token Contracts (HMAC-SHA256 Compatibility)
    # -------------------------------------------------------------------------
    @staticmethod
    def generate_token(user_id: int, username: str, roles: list[str],
                       secret_key: Optional[str] = None,
                       expires_in_seconds: int = 86400) -> str:
        """
        Generates signed URL-safe authentication token containing payload and HMAC-SHA256 signature.
        Maintains 100% backward compatibility with existing FastAPI/telehealth consumers.
        """
        if not secret_key:
            secret_key = os.getenv("DJANGO_SECRET_KEY", "django-insecure-mediconnect-foundation-key-change-in-production-2026")

        key_bytes = secret_key.encode("utf-8")
        payload = {
            "sub": str(user_id),
            "username": username,
            "roles": roles,
            "exp": int(time.time()) + expires_in_seconds
        }
        raw_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
        sig = hmac.new(key_bytes, b64_payload.encode("ascii"), hashlib.sha256).digest()
        b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
        return f"{b64_payload}.{b64_sig}"

    @staticmethod
    def decode_and_validate_token(token: str, secret_key: Optional[str] = None) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validates token signature and expiration.
        Returns: (is_valid, payload_dict, error_message)
        """
        if not token or "." not in token:
            return False, None, "Malformed authentication token."

        parts = token.split(".")
        if len(parts) != 2:
            return False, None, "Invalid token structure."

        b64_payload, b64_sig = parts
        if not secret_key:
            secret_key = os.getenv("DJANGO_SECRET_KEY", "django-insecure-mediconnect-foundation-key-change-in-production-2026")

        key_bytes = secret_key.encode("utf-8")

        # Verify HMAC-SHA256 signature in constant time
        expected_sig = hmac.new(key_bytes, b64_payload.encode("ascii"), hashlib.sha256).digest()
        expected_b64_sig = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")

        if not hmac.compare_digest(b64_sig, expected_b64_sig):
            return False, None, "Invalid token signature."

        # Decode and verify payload
        try:
            # Re-pad base64 string
            padding = "=" * ((4 - len(b64_payload) % 4) % 4)
            raw_json = base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8")
            payload = json.loads(raw_json)
        except Exception:
            return False, None, "Corrupted token payload."

        # Verify expiration
        exp = payload.get("exp")
        if not exp or int(exp) < int(time.time()):
            return False, None, "Authentication token has expired."

        return True, payload, None

    # -------------------------------------------------------------------------
    # Input Format Validation
    # -------------------------------------------------------------------------
    @staticmethod
    def validate_email_format(email: str) -> bool:
        if not email or "@" not in email:
            return False
        pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
        return bool(re.match(pattern, email.strip()))

    @staticmethod
    def validate_username_format(username: str) -> bool:
        if not username or len(username.strip()) < 3 or len(username) > 150:
            return False
        # Alphanumeric with underscores, hyphens, and dots
        return bool(re.match(r"^[a-zA-Z0-9_.-]+$", username.strip()))

    @staticmethod
    def validate_password_strength(password: str) -> Tuple[bool, str]:
        if not password or len(password) < 8:
            return False, "Password must be at least 8 characters in length."
        if not any(c.isupper() for c in password):
            return False, "Password must contain at least one uppercase letter."
        if not any(c.islower() for c in password):
            return False, "Password must contain at least one lowercase letter."
        if not any(c.isdigit() for c in password):
            return False, "Password must contain at least one digit."
        return True, "Password meets complexity requirements."

