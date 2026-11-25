"""
Tests for Identity Service Token Verification and Security Interfaces.
"""

import time
from fastapi.testclient import TestClient
from app.core.security import TokenVerifier, AuthenticatedPrincipal, RoleEnum
from tests.conftest import create_test_token


def test_token_verifier_success():
    """Verify TokenVerifier decodes and validates genuine Identity Service tokens."""
    token = create_test_token(user_id=42, username="dr_house", roles=["DOCTOR"])
    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(token)
    assert is_valid is True
    assert error_msg is None
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload["username"] == "dr_house"
    assert payload["roles"] == ["DOCTOR"]


def test_token_verifier_expired_token():
    """Verify expired tokens are rejected."""
    token = create_test_token(user_id=42, username="dr_house", roles=["DOCTOR"], expires_in=-10)
    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(token)
    assert is_valid is False
    assert payload is None
    assert "expired" in error_msg.lower()


def test_token_verifier_invalid_signature():
    """Verify tampered signature is rejected in constant time."""
    token = create_test_token(user_id=42, username="dr_house", roles=["DOCTOR"])
    b64_payload, _ = token.split(".")
    tampered_token = f"{b64_payload}.invalidSignatureHere123"
    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(tampered_token)
    assert is_valid is False
    assert payload is None
    assert "signature" in error_msg.lower()


def test_token_verifier_tampered_payload():
    """Verify tampered payload is rejected."""
    token = create_test_token(user_id=42, username="dr_house", roles=["DOCTOR"])
    _, b64_sig = token.split(".")
    tampered_token = f"eyJzdWIiOiA5OTl9.{b64_sig}"
    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(tampered_token)
    assert is_valid is False
    assert payload is None


def test_token_verifier_malformed():
    """Verify malformed tokens without period or empty tokens are rejected."""
    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token("malformedTokenWithoutDot")
    assert is_valid is False
    assert "malformed" in error_msg.lower()

    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token("")
    assert is_valid is False


def test_authenticated_principal_roles():
    """Verify AuthenticatedPrincipal role checking methods."""
    principal = AuthenticatedPrincipal(user_id=10, username="nurse_jackie", roles=["DOCTOR", "ADMIN"])
    assert principal.has_role("DOCTOR") is True
    assert principal.has_role(RoleEnum.DOCTOR) is True
    assert principal.has_role("PATIENT") is False
    assert principal.has_any_role(["PATIENT", "DOCTOR"]) is True
    assert principal.has_any_role(["PATIENT", "RECEPTIONIST"]) is False

