"""FastAPI route dependencies."""

from typing import Optional, Dict, Any
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.security import security_scheme, decode_jwt_token, verify_internal_service_key
from app.db.session import get_db


class AuthenticatedUser:
    def __init__(self, user_id: int, role: str):
        self.id = user_id
        self.role = role

    @property
    def is_admin(self) -> bool:
        return self.role in ("admin", "administrator")

    @property
    def is_doctor(self) -> bool:
        return self.role in ("doctor", "provider")

    @property
    def is_patient(self) -> bool:
        return self.role == "patient"

    @property
    def is_staff(self) -> bool:
        return self.role in ("staff", "receptionist", "nurse")


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> AuthenticatedUser:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_jwt_token(credentials.credentials)
    user_id = payload.get("sub") or payload.get("user_id")
    raw_role = payload.get("role")
    if not raw_role and "roles" in payload and payload["roles"]:
        raw_role = payload["roles"][0] if isinstance(payload["roles"], list) else str(payload["roles"])
    role = str(raw_role or "patient").lower()

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identity",
        )

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
        )

    return AuthenticatedUser(user_id=user_id, role=role)


async def require_doctor_or_admin(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    if not (current_user.is_doctor or current_user.is_admin or current_user.is_staff):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires doctor, staff, or admin role",
        )
    return current_user


async def require_admin(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires administrator privileges",
        )
    return current_user


async def verify_service_or_admin(
    x_internal_service_key: Optional[str] = Header(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> bool:
    if x_internal_service_key and verify_internal_service_key(x_internal_service_key):
        return True
    if credentials:
        payload = decode_jwt_token(credentials.credentials)
        if payload.get("role") in ("admin", "administrator"):
            return True
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Requires internal service key or administrator privileges",
    )

