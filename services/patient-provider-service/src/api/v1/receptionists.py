"""
Receptionists API Endpoints
REST endpoints for hospital receptionist profile management.
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.profile_service import ProfileService
from ...schemas import (
    ReceptionistProfileSchema,
    ReceptionistProfileCreateSchema,
    ReceptionistProfileUpdateSchema,
)
from ..dependencies import (
    get_current_user,
    require_receptionist,
    require_admin,
)

router = APIRouter(prefix="/receptionists", tags=["Receptionists"])


@router.get("/me", response_model=ReceptionistProfileSchema, summary="Get authenticated receptionist profile")
def get_my_receptionist_profile(
    current_user: Dict[str, Any] = Depends(require_receptionist),
    db: Session = Depends(get_db)
):
    """Retrieves staff profile for the authenticated receptionist."""
    profile = ProfileService.get_receptionist_by_user_id(db, current_user["id"])
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Receptionist profile not found for authenticated account."
        )
    return profile


@router.get("/{receptionist_id}", response_model=ReceptionistProfileSchema, summary="Get receptionist profile by ID")
def get_receptionist_by_id(
    receptionist_id: int,
    current_user: Dict[str, Any] = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Retrieves receptionist profile by primary key (Admin only)."""
    profile = ProfileService.get_receptionist_by_id(db, receptionist_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Receptionist profile with ID {receptionist_id} not found."
        )
    return profile


@router.post("", response_model=ReceptionistProfileSchema, status_code=status.HTTP_201_CREATED, summary="Create receptionist profile (Admin only)")
def create_receptionist_profile(
    payload: ReceptionistProfileCreateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Provisions a new receptionist profile (Admin only)."""
    try:
        return ProfileService.create_receptionist_profile(
            db=db,
            user_id=payload.user_id,
            staff_id=payload.staff_id,
            desk_location=payload.desk_location or "",
            shift_details=payload.shift_details or ""
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.put("/{receptionist_id}", response_model=ReceptionistProfileSchema, summary="Update receptionist profile (Admin only)")
def update_receptionist_profile(
    receptionist_id: int,
    payload: ReceptionistProfileUpdateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Updates receptionist profile details (Admin only)."""
    try:
        kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
        return ProfileService.update_receptionist_profile(db, receptionist_id, **kwargs)
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))
