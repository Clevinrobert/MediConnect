"""
Doctors API Endpoints
REST endpoints for doctor search, public credentials directory, and doctor self-profile management.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from dependencies.auth import get_current_user, require_role
from shared.permissions.rbac import RoleEnum
from shared.services.profile_service import ProfileService
from schemas.profile import (
    DoctorPublicSchema,
    DoctorProfileUpdateSchema,
)

router = APIRouter(tags=["Doctors"])


@router.get("/doctors", response_model=List[DoctorPublicSchema])
def search_doctors(
    q: Optional[str] = Query(None, description="Search by doctor name or bio keywords"),
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    speciality_id: Optional[int] = Query(None, description="Filter by speciality ID"),
    telehealth_only: bool = Query(False, description="Filter only doctors offering telehealth")
):
    """Searches active hospital doctors with filtering by department, speciality, and telehealth availability."""
    return ProfileService.search_doctors(
        query=q,
        department_id=department_id,
        speciality_id=speciality_id,
        telehealth_only=telehealth_only
    )


@router.get("/doctors/me", response_model=DoctorPublicSchema)
def get_my_doctor_profile(
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Retrieves authenticated doctor's full clinical credentials and profile."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    return profile


@router.put("/doctors/me", response_model=DoctorPublicSchema)
def update_my_doctor_profile(
    payload: DoctorProfileUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Updates authenticated doctor's qualifications, bio, consultation fee, and telehealth status."""
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    try:
        updated = ProfileService.update_doctor_profile(current_user["id"], **update_data)
        return updated
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/doctors/{doctor_id}", response_model=DoctorPublicSchema)
def get_doctor_by_id(doctor_id: int):
    """Retrieves public doctor profile by doctor ID."""
    profile = ProfileService.get_doctor_profile_by_id(doctor_id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Doctor with ID {doctor_id} not found.")
    return profile
