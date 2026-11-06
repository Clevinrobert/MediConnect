"""
Patients API Endpoints
REST endpoints for patient profile management, demographics, and baseline medical summary.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from dependencies.auth import require_role
from shared.permissions.rbac import RoleEnum
from shared.services.profile_service import ProfileService
from schemas.profile import (
    PatientProfileSchema,
    PatientProfileUpdateSchema,
)

router = APIRouter(tags=["Patients"])


@router.get("/patients/me", response_model=PatientProfileSchema)
def get_my_patient_profile(
    current_user: dict = Depends(require_role([RoleEnum.PATIENT.value]))
):
    """Retrieves authenticated patient's personal demographics and confidential medical summary."""
    try:
        profile = ProfileService.get_or_create_patient_profile(current_user["id"])
        return profile
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/patients/me", response_model=PatientProfileSchema)
def update_my_patient_profile(
    payload: PatientProfileUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.PATIENT.value]))
):
    """Updates authenticated patient's demographics, emergency contact, and baseline health details."""
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    try:
        updated = ProfileService.update_patient_profile(current_user["id"], **update_data)
        return updated
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
