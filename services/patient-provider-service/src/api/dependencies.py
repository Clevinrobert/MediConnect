"""
Authentication and Authorization Dependencies for Patient & Provider Service.
Validates HMAC-SHA256 Bearer tokens and enforces Role-Based Access Control (RBAC).
"""

from typing import List, Dict, Any, Callable
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from ..security import TokenVerifier, has_role, RoleEnum

security_scheme = HTTPBearer(auto_error=True)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme)
) -> Dict[str, Any]:
    """
    Extracts Bearer token, validates HMAC signature and expiration,
    and returns token user claims.
    """
    token = credentials.credentials
    is_valid, payload, error_msg = TokenVerifier.decode_and_validate_token(token)

    if not is_valid or not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid or expired authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "id": int(payload.get("sub", 0)),
        "username": payload.get("username", ""),
        "roles": payload.get("roles", []),
    }


def require_roles(
    allowed_roles: List[str],
    allow_admin: bool = True
) -> Callable:
    """Factory creating an endpoint dependency that enforces required role access."""
    def role_checker(
        current_user: Dict[str, Any] = Depends(get_current_user)
    ) -> Dict[str, Any]:
        user_roles = current_user.get("roles", [])
        if not has_role(user_roles, allowed_roles, allow_admin=allow_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Permitted roles: {', '.join(allowed_roles)}.",
            )
        return current_user

    return role_checker


require_admin = require_roles([RoleEnum.ADMIN.value], allow_admin=True)
require_doctor = require_roles([RoleEnum.DOCTOR.value], allow_admin=True)
require_patient = require_roles([RoleEnum.PATIENT.value], allow_admin=True)
require_receptionist = require_roles([RoleEnum.RECEPTIONIST.value], allow_admin=True)
require_clinical_or_admin = require_roles(
    [RoleEnum.DOCTOR.value, RoleEnum.ADMIN.value, RoleEnum.RECEPTIONIST.value],
    allow_admin=True
)
