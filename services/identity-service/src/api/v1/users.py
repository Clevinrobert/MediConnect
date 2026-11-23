"""
User Administration API Endpoints (Admin RBAC required)
Enforces strict ADMIN role checking for all hospital user provisioning and management.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, status, Depends, Query

from ...schemas import (
    UserProfileResponse,
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    StatusToggleRequest,
)
from ...services.user_service import UserService
from ..dependencies import require_admin, get_current_user

router = APIRouter(prefix="/admin/users", tags=["User Administration"])


@router.get(
    "",
    response_model=List[UserProfileResponse],
    summary="List users with filtering and pagination (Admin only)",
    dependencies=[Depends(require_admin)],
)
def list_users(
    query: Optional[str] = Query(None, description="Search term for username, email or phone"),
    role: Optional[str] = Query(None, description="Filter by role: PATIENT, DOCTOR, ADMIN, RECEPTIONIST"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    limit: int = Query(50, ge=1, le=200, description="Page limit"),
    offset: int = Query(0, ge=0, description="Offset"),
):
    """Lists users matching query parameters."""
    users = UserService.list_users(
        query=query,
        role=role,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return [
        UserProfileResponse(
            id=u["id"],
            username=u["username"],
            email=u["email"],
            phone=u.get("phone"),
            is_active=u["is_active"],
            is_verified=u["is_verified"],
            roles=u["roles"],
        )
        for u in users
    ]


@router.get(
    "/{user_id}",
    response_model=UserProfileResponse,
    summary="Get user details by ID (Admin only)",
    dependencies=[Depends(require_admin)],
)
def get_user_by_id(user_id: int):
    """Retrieves user profile and assigned roles by ID."""
    user = UserService.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found.",
        )
    return UserProfileResponse(
        id=user["id"],
        username=user["username"],
        email=user["email"],
        phone=user.get("phone"),
        is_active=user["is_active"],
        is_verified=user["is_verified"],
        roles=user["roles"],
    )


@router.post(
    "",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Provision a new user account with assigned roles (Admin only)",
)
def create_user(
    request: AdminUserCreateRequest,
    current_admin: Dict[str, Any] = Depends(require_admin),
):
    """Provisions a user account and assigns roles."""
    try:
        user = UserService.admin_create_user(
            username=request.username,
            email=request.email,
            password=request.password,
            roles=request.roles,
            phone=request.phone,
            is_active=request.is_active,
            is_verified=request.is_verified,
            assigned_by_user_id=current_admin["id"],
        )
        return UserProfileResponse(
            id=user["id"],
            username=user["username"],
            email=user["email"],
            phone=user.get("phone"),
            is_active=user["is_active"],
            is_verified=user["is_verified"],
            roles=user["roles"],
        )
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        )


@router.put(
    "/{user_id}",
    response_model=UserProfileResponse,
    summary="Update user details and roles (Admin only)",
)
def update_user(
    user_id: int,
    request: AdminUserUpdateRequest,
    current_admin: Dict[str, Any] = Depends(require_admin),
):
    """Updates user email, phone, active status, or assigned roles."""
    try:
        user = UserService.admin_update_user(
            user_id=user_id,
            email=request.email,
            phone=request.phone,
            roles=request.roles,
            is_active=request.is_active,
            is_verified=request.is_verified,
            assigned_by_user_id=current_admin["id"],
        )
        return UserProfileResponse(
            id=user["id"],
            username=user["username"],
            email=user["email"],
            phone=user.get("phone"),
            is_active=user["is_active"],
            is_verified=user["is_verified"],
            roles=user["roles"],
        )
    except ValueError as err:
        msg = str(err)
        status_code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=msg)


@router.patch(
    "/{user_id}/status",
    response_model=UserProfileResponse,
    summary="Activate or deactivate user account (Admin only)",
)
def set_user_status(
    user_id: int,
    request: StatusToggleRequest,
    current_admin: Dict[str, Any] = Depends(require_admin),
):
    """
    Activates or deactivates user account.
    Enforces self-deactivation guard: Administrators cannot deactivate themselves.
    """
    try:
        user = UserService.set_user_status(
            user_id=user_id,
            is_active=request.is_active,
            requesting_user_id=current_admin["id"],
        )
        return UserProfileResponse(
            id=user["id"],
            username=user["username"],
            email=user["email"],
            phone=user.get("phone"),
            is_active=user["is_active"],
            is_verified=user["is_verified"],
            roles=user["roles"],
        )
    except ValueError as err:
        msg = str(err)
        status_code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=msg)
