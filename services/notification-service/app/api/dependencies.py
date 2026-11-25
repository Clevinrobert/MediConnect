"""
API Dependencies for Notification Service.
Provides database sessions, authenticated principal extraction, and role enforcement.
"""

from typing import List, Callable
from fastapi import Depends, HTTPException, Header, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.security import (
    TokenVerifier,
    AuthenticatedPrincipal,
    verify_internal_service_key,
)


def get_current_user(
    authorization: str = Header(None, description="Bearer token in Authorization header")
) -> AuthenticatedPrincipal:
    """Validates Authorization: Bearer <token> and extracts AuthenticatedPrincipal."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header is required (Format: Bearer <token>).",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization scheme. Use 'Bearer <token>'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(token)
    if not is_valid or not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid or expired authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id_raw = payload.get("sub") or payload.get("id") or payload.get("user_id")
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

    roles = payload.get("roles", [])
    if not roles and payload.get("role"):
        roles = [payload["role"]]
    elif isinstance(roles, str):
        roles = [roles]

    return AuthenticatedPrincipal(
        user_id=user_id,
        username=payload.get("username", payload.get("email", "")),
        roles=roles,
    )


def require_role(allowed_roles: List[str]) -> Callable:
    """Restricts endpoint access to specific canonical roles."""
    allowed_set = {r.upper() for r in allowed_roles}

    def role_checker(
        current_user: AuthenticatedPrincipal = Depends(get_current_user)
    ) -> AuthenticatedPrincipal:
        if not current_user.roles_set.intersection(allowed_set):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Required role ({', '.join(allowed_roles)}) not possessed.",
            )
        return current_user

    return role_checker


def require_internal_service(
    x_internal_service_key: str = Header(None, alias="X-Internal-Service-Key")
) -> bool:
    """Enforces machine-to-machine internal service authentication."""
    if not x_internal_service_key or not verify_internal_service_key(x_internal_service_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal service key.",
        )
    return True
