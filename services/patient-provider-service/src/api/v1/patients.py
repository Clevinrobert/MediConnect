"""
Patients API Endpoints
REST endpoints for patient demographics and confidential baseline medical summaries.
"""

from typing import Optional, Dict, Any, List, Union
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.patient_service import PatientService
from ...schemas import (
    PatientProfileSchema,
    PatientAdministrativeProfileSchema,
    PatientProfileCreateSchema,
    PatientProfileUpdateSchema,
    PatientListPageSchema,
    PatientListItemSchema,
)
from ..dependencies import (
    get_current_user,
    require_patient,
    require_clinical_or_admin,
    require_admin,
)

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get("/me", response_model=PatientProfileSchema, summary="Get authenticated patient profile")
def get_my_patient_profile(
    current_user: Dict[str, Any] = Depends(require_patient),
    db: Session = Depends(get_db)
):
    """Retrieves personal demographics and medical history for the authenticated patient."""
    return PatientService.get_or_create_patient_profile(db, current_user["id"])


@router.put("/me", response_model=PatientProfileSchema, summary="Update authenticated patient profile")
def update_my_patient_profile(
    payload: PatientProfileUpdateSchema,
    current_user: Dict[str, Any] = Depends(require_patient),
    db: Session = Depends(get_db)
):
    """Updates personal demographics and medical history for the authenticated patient."""
    kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
    return PatientService.update_patient_profile(db, current_user["id"], **kwargs)


@router.get("", response_model=PatientListPageSchema, summary="List patients (Staff only)")
def list_patients(
    query: Optional[str] = Query(None, description="Search term for name or contact"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(require_clinical_or_admin),
    db: Session = Depends(get_db)
):
    """Lists patient demographics with pagination. Restricted to clinical and administrative staff."""
    items, total = PatientService.list_patients(db, query=query, page=page, page_size=page_size)
    total_pages = (total + page_size - 1) // page_size if page_size else 1
    return PatientListPageSchema(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=[PatientListItemSchema.model_validate(p) for p in items]
    )


@router.get("/{patient_id}", response_model=Union[PatientProfileSchema, PatientAdministrativeProfileSchema], summary="Get patient profile by ID")
def get_patient_by_id(
    patient_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieves patient profile.
    - PATIENT / Profile Owner: Full profile with medical_history_summary.
    - DOCTOR / ADMIN: Full profile with clinical summary.
    - RECEPTIONIST: Administrative demographics only (medical_history_summary is strictly excluded).
    """
    profile = PatientService.get_patient_by_id(db, patient_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found."
        )

    user_roles = current_user.get("roles", [])
    is_owner = (profile.user_id == current_user["id"])
    is_doctor = "DOCTOR" in user_roles
    is_admin = "ADMIN" in user_roles
    is_receptionist = "RECEPTIONIST" in user_roles

    # Patient isolation: Non-staff can only view their own record
    if not (is_doctor or is_admin or is_receptionist) and not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You can only view your own medical profile."
        )

    # Receptionists receive administrative demographics only — clinical summary is completely excluded
    if is_receptionist and not (is_doctor or is_admin or is_owner):
        return PatientAdministrativeProfileSchema.model_validate(profile)

    return PatientProfileSchema.model_validate(profile)


@router.get("/user/{user_id}", response_model=Union[PatientProfileSchema, PatientAdministrativeProfileSchema], summary="Get patient profile by user ID")
def get_patient_by_user_id(
    user_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieves patient profile by cross-service user ID.
    Enforces role-specific schema: RECEPTIONIST receives administrative demographics only.
    """
    user_roles = current_user.get("roles", [])
    is_owner = (user_id == current_user["id"])
    is_doctor = "DOCTOR" in user_roles
    is_admin = "ADMIN" in user_roles
    is_receptionist = "RECEPTIONIST" in user_roles

    # Patient isolation: Non-staff can only view their own record
    if not (is_doctor or is_admin or is_receptionist) and not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You can only view your own medical profile."
        )

    profile = PatientService.get_patient_by_user_id(db, user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient profile for user_id {user_id} not found."
        )

    # Receptionists receive administrative demographics only
    if is_receptionist and not (is_doctor or is_admin or is_owner):
        return PatientAdministrativeProfileSchema.model_validate(profile)

    return PatientProfileSchema.model_validate(profile)


@router.post("", response_model=Union[PatientProfileSchema, PatientAdministrativeProfileSchema], status_code=status.HTTP_201_CREATED, summary="Create patient profile")
def create_patient_profile(
    payload: PatientProfileCreateSchema,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Creates a patient profile. Accessible by the user themselves or administrative staff.
    Receptionists cannot record clinical summaries (medical_history_summary is reset to empty).
    """
    user_roles = current_user.get("roles", [])
    is_staff = any(r in user_roles for r in ["ADMIN", "RECEPTIONIST"])
    is_owner = (payload.user_id == current_user["id"])

    if not is_staff and not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot create a profile for another user ID."
        )

    kwargs = payload.model_dump()
    u_id = kwargs.pop("user_id")

    # Receptionists cannot submit clinical medical history summaries
    is_receptionist_only = ("RECEPTIONIST" in user_roles and not any(r in user_roles for r in ["ADMIN", "DOCTOR"]))
    if is_receptionist_only:
        kwargs["medical_history_summary"] = ""

    try:
        profile = PatientService.create_patient_profile(db, u_id, **kwargs)
        if is_receptionist_only and not is_owner:
            return PatientAdministrativeProfileSchema.model_validate(profile)
        return PatientProfileSchema.model_validate(profile)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
