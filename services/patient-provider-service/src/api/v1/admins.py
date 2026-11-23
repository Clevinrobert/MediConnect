"""
Admins API Endpoints
REST endpoints for hospital administrator governance profiles.
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.profile_service import ProfileService
from ...schemas import (
    AdminProfileSchema,
    AdminProfileCreateSchema,
    AdminProfileUpdateSchema,
)
from ..dependencies import (
    require_admin,
)

router = APIRouter(prefix="/admins", tags=["Administrators"])


@router.get("/me", response_model=AdminProfileSchema, summary="Get authenticated admin profile")
def get_my_admin_profile(
    current_user: Dict[str, Any] = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Retrieves governance profile for the authenticated administrator."""
    profile = ProfileService.get_admin_by_user_id(db, current_user["id"])
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Administrator profile not found for authenticated account."
        )
    return profile


@router.get("/{admin_id}", response_model=AdminProfileSchema, summary="Get admin profile by ID (Admin only)")
def get_admin_by_id(
    admin_id: int,
    current_user: Dict[str, Any] = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Retrieves administrator profile by ID."""
    profile = ProfileService.get_admin_by_id(db, admin_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Administrator profile with ID {admin_id} not found."
        )
    return profile


@router.post("", response_model=AdminProfileSchema, status_code=status.HTTP_201_CREATED, summary="Create admin profile (Admin only)")
def create_admin_profile(
    payload: AdminProfileCreateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Provisions a new hospital administrator profile."""
    try:
        return ProfileService.create_admin_profile(
            db=db,
            user_id=payload.user_id,
            employee_id=payload.employee_id,
            department_access=payload.department_access or "GLOBAL",
            office_location=payload.office_location or "Executive Suite 100",
            is_master_admin=payload.is_master_admin if payload.is_master_admin is not None else True
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.put("/{admin_id}", response_model=AdminProfileSchema, summary="Update admin profile (Admin only)")
def update_admin_profile(
    admin_id: int,
    payload: AdminProfileUpdateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Updates administrator profile details."""
    try:
        kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
        return ProfileService.update_admin_profile(db, admin_id, **kwargs)
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))
