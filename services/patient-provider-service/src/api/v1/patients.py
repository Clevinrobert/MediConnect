"""
Patients API Endpoints
REST endpoints for patient demographics and confidential baseline medical summaries.
"""

from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.patient_service import PatientService
from ...schemas import (
    PatientProfileSchema,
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


@router.get("/{patient_id}", response_model=PatientProfileSchema, summary="Get patient profile by ID")
def get_patient_by_id(
    patient_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves patient profile. Accessible by DOCTOR, ADMIN, RECEPTIONIST, or the patient themselves."""
    profile = PatientService.get_patient_by_id(db, patient_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient with ID {patient_id} not found."
        )

    # Patient isolation: Patients can only view their own record
    user_roles = current_user.get("roles", [])
    is_staff = any(r in user_roles for r in ["ADMIN", "DOCTOR", "RECEPTIONIST"])
    if not is_staff and profile.user_id != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You can only view your own medical profile."
        )

    return profile


@router.get("/user/{user_id}", response_model=PatientProfileSchema, summary="Get patient profile by user ID")
def get_patient_by_user_id(
    user_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves patient profile by user ID."""
    user_roles = current_user.get("roles", [])
    is_staff = any(r in user_roles for r in ["ADMIN", "DOCTOR", "RECEPTIONIST"])
    if not is_staff and user_id != current_user["id"]:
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
    return profile


@router.post("", response_model=PatientProfileSchema, status_code=status.HTTP_201_CREATED, summary="Create patient profile")
def create_patient_profile(
    payload: PatientProfileCreateSchema,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Creates a patient profile. Accessible by the user themselves or administrative staff."""
    user_roles = current_user.get("roles", [])
    is_staff = any(r in user_roles for r in ["ADMIN", "RECEPTIONIST"])
    if not is_staff and payload.user_id != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot create a profile for another user ID."
        )

    try:
        kwargs = payload.model_dump()
        u_id = kwargs.pop("user_id")
        return PatientService.create_patient_profile(db, u_id, **kwargs)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
