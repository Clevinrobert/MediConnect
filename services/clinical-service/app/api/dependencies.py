"""
API Dependencies for Clinical Service.
Provides database sessions, authenticated principal extraction, and role enforcement.
"""

from typing import List, Callable
from fastapi import Depends, HTTPException, Header, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.security import (
    TokenVerifier,
    AuthenticatedPrincipal,
    RoleEnum,
    get_current_principal,
)


def get_current_user(
    authorization: str = Header(None, description="Bearer token in Authorization header")
) -> AuthenticatedPrincipal:
    """
    Validates Authorization: Bearer <token> and extracts AuthenticatedPrincipal.
    Works with both header extraction and swagger UI.
    """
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

    roles = payload.get("roles", [])
    if isinstance(roles, str):
        roles = [roles]

    return AuthenticatedPrincipal(
        user_id=user_id,
        username=payload.get("username", ""),
        roles=roles,
    )


def require_role(allowed_roles: List[str]) -> Callable:
    """
    Role-based access control dependency factory.
    Restricts endpoint access to specific canonical roles.
    """
    allowed_set = {r.upper() for r in allowed_roles}

    def role_checker(
        current_user: AuthenticatedPrincipal = Depends(get_current_user)
    ) -> AuthenticatedPrincipal:
        user_roles = current_user.roles_set
        if not user_roles.intersection(allowed_set):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Required role ({', '.join(allowed_roles)}) not possessed.",
            )
        return current_user

    return role_checker

