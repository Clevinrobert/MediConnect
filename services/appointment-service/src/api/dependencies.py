"""
API Dependencies for Appointment Service
Provides authentication token parsing, role verification, and helper utilities.
"""

from datetime import time
from typing import List, Callable, Dict, Any, Optional
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from ..database import get_db
from ..security import TokenVerifier, RoleEnum, has_role

bearer_scheme = HTTPBearer(auto_error=False)


def _parse_time_str(val: str) -> time:
    """Parses HH:MM string into datetime.time object."""
    try:
        parts = val.strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid time format '{val}'. Expected 'HH:MM'."
        )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
) -> Dict[str, Any]:
    """
    Extracts and validates JWT bearer token from the Authorization header.
    Returns decoded user payload: {'id': int, 'username': str, 'roles': List[str]}.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(credentials.credentials)
    if not is_valid or not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("id") or payload.get("user_id") or payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload is missing user identification.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Convert user_id to integer if numeric
    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        pass

    roles = payload.get("roles", [])
    if isinstance(roles, str):
        roles = [roles]

    return {
        "id": user_id,
        "username": payload.get("username", "anonymous"),
        "email": payload.get("email", ""),
        "roles": roles,
    }


def require_role(allowed_roles: List[str]) -> Callable:
    """Dependency factory checking that the authenticated user possesses an authorized role."""
    def role_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_roles = current_user.get("roles", [])
        if not has_role(user_roles, allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. You do not possess the required permissions for this resource."
            )
        return current_user
    return role_checker

