"""
Authentication Service
Centralized authentication business logic for password verification,
token contracts, and credential validation.
"""

from typing import Optional, Dict, Any, Tuple
from ..security import SecurityService


class AuthService:
    """Provides centralized authentication algorithms and token contracts."""

    @staticmethod
    def hash_password(plain_password: str) -> str:
        return SecurityService.hash_password(plain_password)

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        return SecurityService.verify_password(plain_password, hashed_password)

    @staticmethod
    def generate_token(user_id: int, username: str, roles: list[str],
                       secret_key: Optional[str] = None,
                       expires_in_seconds: int = 86400) -> str:
        return SecurityService.generate_token(user_id, username, roles, secret_key, expires_in_seconds)

    @staticmethod
    def decode_and_validate_token(token: str, secret_key: Optional[str] = None) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        return SecurityService.decode_and_validate_token(token, secret_key)

