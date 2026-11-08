"""
FastAPI Authentication Dependencies
Unified authentication and RBAC dependency injectors.
"""

from typing import Optional, List
from fastapi import Header, HTTPException, status, Depends
from shared.services.auth_service import AuthService
from shared.permissions.rbac import has_role, RoleEnum


async def get_current_user(authorization: Optional[str] = Header(None)) -> dict:
    """
    Extracts and validates the authentication token from Authorization: Bearer <token>.
    Establishes the common authentication contract between FastAPI and Django.
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header is required (Format: Bearer <token>).",
            headers={"WWW-Authenticate": "Bearer"}
        )

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization scheme. Use 'Bearer <token>'.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    is_valid, payload, error_msg = AuthService.decode_and_validate_token(token)
    if not is_valid or not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid or expired authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return {
        "id": int(payload.get("sub", 0)),
        "username": payload.get("username", ""),
        "roles": payload.get("roles", []),
    }


def require_role(allowed_roles: List[str]):
    """Factory creating an endpoint dependency that enforces required role access."""
    async def role_checker(current_user: dict = Depends(get_current_user)) -> dict:
        user_roles = current_user.get("roles", [])
        if not has_role(user_roles, allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: User does not possess any of the permitted roles: {', '.join(allowed_roles)}."
            )
        return current_user
    return role_checker

