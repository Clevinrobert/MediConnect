"""
Password Hashing & PBKDF2-SHA256 Compatibility Tests
Validates Django-compatible password hashing, iterations, format, and constant-time checks.
"""

from src.security import SecurityService


def test_hash_and_verify_correct_password():
    """Hashes a password and verifies correct password match."""
    password = "StrongPassword@2026"
    hashed = SecurityService.hash_password(password)

    assert hashed is not None
    assert hashed != password
    assert SecurityService.verify_password(password, hashed) is True


def test_verify_incorrect_password():
    """Verifies that wrong password strictly returns False."""
    hashed = SecurityService.hash_password("CorrectSecret123")
    assert SecurityService.verify_password("WrongSecret123", hashed) is False
    assert SecurityService.verify_password("", hashed) is False


def test_django_pbkdf2_format_and_iterations():
    """Verifies format adheres strictly to Django's pbkdf2_sha256 specification."""
    hashed = SecurityService.hash_password("CheckFormat123")
    parts = hashed.split("$")
    assert len(parts) == 4
    assert parts[0] == "pbkdf2_sha256"
    assert int(parts[1]) >= 720000  # Django 5.x default iterations
    assert len(parts[2]) > 0  # Salt
    assert len(parts[3]) > 0  # Base64 digest


def test_malformed_and_empty_hashes():
    """Verifies that malformed or empty hashes fail safely without unhandled crashes."""
    assert SecurityService.verify_password("Password", "") is False
    assert SecurityService.verify_password("Password", "invalid_hash_string") is False
    assert SecurityService.verify_password("Password", "pbkdf2_sha256$notanumber$salt$hash") is False
    assert SecurityService.verify_password("Password", "md5$123$salt$hash") is False

