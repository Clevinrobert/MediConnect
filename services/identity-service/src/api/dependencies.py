"""
Authentication and Authorization Dependencies for FastAPI.
Enforces Bearer token validation and Role-Based Access Control (RBAC).
"""

from typing import List, Dict, Any, Callable
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from ..security import SecurityService
from ..rbac import has_role, RoleEnum
from ..services.user_service import UserService

# Auto-error enabled HTTPBearer scheme
security_scheme = HTTPBearer(auto_error=True)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme)
) -> Dict[str, Any]:
    """
    Extracts Bearer token, validates HMAC-SHA256 signature and expiration,
    and returns the verified user dictionary.
    """
    token = credentials.credentials
    is_valid, payload, error_msg = SecurityService.decode_and_validate_token(token)

    if not is_valid or not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = int(payload.get("sub", 0))
    user = UserService.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user account no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    return user


def require_roles(
    allowed_roles: List[str],
    allow_admin: bool = True
) -> Callable:
    """
    Factory creating a dependency that enforces the user possesses
    at least one of the specified roles.
    """
    def role_checker(
        current_user: Dict[str, Any] = Depends(get_current_user)
    ) -> Dict[str, Any]:
        user_roles = current_user.get("roles", [])
        if not has_role(user_roles, allowed_roles, allow_admin=allow_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {', '.join(allowed_roles)}.",
            )
        return current_user

    return role_checker


# Convenient pre-configured dependency shortcuts
require_admin = require_roles([RoleEnum.ADMIN.value], allow_admin=True)
require_doctor = require_roles([RoleEnum.DOCTOR.value], allow_admin=True)
require_patient = require_roles([RoleEnum.PATIENT.value], allow_admin=True)
require_receptionist = require_roles([RoleEnum.RECEPTIONIST.value], allow_admin=True)
