"""
Token Authentication & Contract Compatibility Tests
Validates signed HMAC-SHA256 token contracts, expiration, and tamper detection.
"""

import time
import base64
import json
from src.security import SecurityService


def test_generate_and_validate_token():
    """Generates a valid HMAC-SHA256 token and verifies decoded payload contents."""
    user_id = 42
    username = "test_user"
    roles = ["DOCTOR", "ADMIN"]

    token = SecurityService.generate_token(user_id=user_id, username=username, roles=roles)
    assert token is not None
    assert "." in token

    is_valid, payload, error_msg = SecurityService.decode_and_validate_token(token)
    assert is_valid is True
    assert error_msg is None
    assert payload["sub"] == str(user_id)
    assert payload["username"] == username
    assert payload["roles"] == roles
    assert payload["exp"] > time.time()


def test_tampered_payload_rejected():
    """Altering payload bytes must cause signature verification failure."""
    token = SecurityService.generate_token(user_id=10, username="legit_user", roles=["PATIENT"])
    b64_payload, b64_sig = token.split(".")

    # Tamper with the payload (escalate role to ADMIN)
    padding = "=" * ((4 - len(b64_payload) % 4) % 4)
    raw = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
    raw["roles"] = ["ADMIN"]
    tampered_b64 = base64.urlsafe_b64encode(json.dumps(raw).encode("utf-8")).decode("ascii").rstrip("=")

    tampered_token = f"{tampered_b64}.{b64_sig}"
    is_valid, payload, error_msg = SecurityService.decode_and_validate_token(tampered_token)

    assert is_valid is False
    assert payload is None
    assert "signature" in error_msg.lower()


def test_expired_token_rejected():
    """Tokens past expiration must be rejected with expiration error message."""
    token = SecurityService.generate_token(
        user_id=1,
        username="expired_user",
        roles=["PATIENT"],
        expires_in_seconds=-60  # Expired 60 seconds ago
    )
    is_valid, payload, error_msg = SecurityService.decode_and_validate_token(token)

    assert is_valid is False
    assert payload is None
    assert "expired" in error_msg.lower()


def test_malformed_tokens_rejected():
    """Malformed tokens must fail validation gracefully."""
    for malformed in ["", "not_a_token", "one.two.three", ".invalid", "invalid."]:
        is_valid, payload, error_msg = SecurityService.decode_and_validate_token(malformed)
        assert is_valid is False
        assert payload is None
        assert error_msg is not None

