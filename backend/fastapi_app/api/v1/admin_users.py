"""
Admin Users API Endpoints
REST endpoints for hospital administrator user lifecycle and role management.
Enforces strict ADMIN RBAC, self-deactivation guards, and non-destructive data preservation.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from dependencies.auth import get_current_user, require_role
from shared.permissions.rbac import RoleEnum
from shared.services.user_service import UserService
from schemas.profile import (
    AdminUserResponseSchema,
    AdminUserCreateSchema,
    AdminUserUpdateSchema,
    StatusToggleSchema,
)

router = APIRouter(prefix="/admin/users", tags=["Admin User Management"])


@router.get("", response_model=List[AdminUserResponseSchema])
def list_admin_users(
    q: Optional[str] = Query(None, description="Search by username, email, or phone"),
    role: Optional[str] = Query(None, description="Filter by assigned system role"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Lists system user accounts with optional filtering by role, status, and query.
    Requires ADMIN authority.
    """
    return UserService.list_users(
        query=q,
        role=role.upper() if role else None,
        is_active=is_active,
        limit=limit,
        offset=offset
    )


@router.get("/{user_id}", response_model=AdminUserResponseSchema)
def get_admin_user(
    user_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Retrieves full details for a specific user account.
    Requires ADMIN authority.
    """
    user_data = UserService.get_user_by_id(user_id)
    if not user_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found."
        )
    return user_data


@router.post("", response_model=AdminUserResponseSchema, status_code=status.HTTP_201_CREATED)
def create_admin_user(
    payload: AdminUserCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Provisions a new hospital user account with specified roles and initializes
    corresponding domain profiles atomically.
    Requires ADMIN authority.
    """
    try:
        created = UserService.admin_create_user(
            username=payload.username,
            email=payload.email,
            password=payload.password,
            roles=payload.roles,
            phone=payload.phone,
            is_active=payload.is_active,
            is_verified=payload.is_verified,
            assigned_by_id=current_user["id"]
        )
        return created
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create user: {str(e)}"
        )


@router.put("/{user_id}", response_model=AdminUserResponseSchema)
def update_admin_user(
    user_id: int,
    payload: AdminUserUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Updates user credentials, phone, assigned roles, and active/verified states.
    Prevents administrators from removing their own ADMIN role or deactivating themselves.
    Requires ADMIN authority.
    """
    try:
        updated = UserService.admin_update_user(
            user_id=user_id,
            email=payload.email,
            phone=payload.phone,
            roles=payload.roles,
            is_active=payload.is_active,
            is_verified=payload.is_verified,
            requesting_user_id=current_user["id"]
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to update user: {str(e)}"
        )


@router.patch("/{user_id}/status", response_model=AdminUserResponseSchema)
def toggle_admin_user_status(
    user_id: int,
    payload: StatusToggleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Toggles user account active/inactive state.
    Strictly forbids self-deactivation by the currently authenticated administrator.
    Requires ADMIN authority.
    """
    try:
        updated = UserService.toggle_user_status(
            user_id=user_id,
            is_active=payload.is_active,
            requesting_user_id=current_user["id"]
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to change user status: {str(e)}"
        )

