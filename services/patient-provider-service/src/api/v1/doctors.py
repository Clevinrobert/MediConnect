"""
Doctors API Endpoints
REST endpoints for doctor search, public credentials directory, and doctor self-management.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.doctor_service import DoctorService
from ...schemas import (
    DoctorPublicSchema,
    DoctorCreateSchema,
    DoctorProfileUpdateSchema,
    DoctorSpecialityAssignSchema,
    StatusToggleSchema,
)
from ..dependencies import (
    get_current_user,
    require_doctor,
    require_admin,
)

router = APIRouter(prefix="/doctors", tags=["Doctors"])


@router.get("", response_model=List[DoctorPublicSchema], summary="Search doctor directory")
def search_doctors(
    q: Optional[str] = Query(None, description="Search by license, qualifications, or bio"),
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    speciality_id: Optional[int] = Query(None, description="Filter by speciality ID"),
    telehealth_only: bool = Query(False, description="Filter only doctors offering telehealth"),
    is_active: Optional[bool] = Query(True, description="Filter active doctors"),
    db: Session = Depends(get_db)
):
    """Searches active hospital doctors with filtering by department, speciality, and telehealth availability."""
    return DoctorService.search_doctors(
        db,
        query=q,
        department_id=department_id,
        speciality_id=speciality_id,
        telehealth_only=telehealth_only,
        is_active=is_active
    )


@router.get("/me", response_model=DoctorPublicSchema, summary="Get authenticated doctor profile")
def get_my_doctor_profile(
    current_user: Dict[str, Any] = Depends(require_doctor),
    db: Session = Depends(get_db)
):
    """Retrieves full clinical credentials for the authenticated doctor."""
    profile = DoctorService.get_doctor_by_user_id(db, current_user["id"])
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found for authenticated account."
        )
    return profile


@router.put("/me", response_model=DoctorPublicSchema, summary="Update authenticated doctor profile")
def update_my_doctor_profile(
    payload: DoctorProfileUpdateSchema,
    current_user: Dict[str, Any] = Depends(require_doctor),
    db: Session = Depends(get_db)
):
    """Updates doctor qualifications, bio, consultation fee, and telehealth availability."""
    doc = DoctorService.get_doctor_by_user_id(db, current_user["id"])
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found."
        )
    kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
    try:
        return DoctorService.update_doctor(db, doc["id"], **kwargs)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.get("/{doctor_id}", response_model=DoctorPublicSchema, summary="Get doctor profile by ID")
def get_doctor_by_id(doctor_id: int, db: Session = Depends(get_db)):
    """Retrieves public doctor profile by doctor ID."""
    doc = DoctorService.get_doctor_by_id(db, doctor_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor with ID {doctor_id} not found."
        )
    return doc


@router.post("", response_model=DoctorPublicSchema, status_code=status.HTTP_201_CREATED, summary="Create doctor profile (Admin only)")
def create_doctor(
    payload: DoctorCreateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Provisions a new doctor profile (Admin only)."""
    try:
        return DoctorService.create_doctor(
            db=db,
            user_id=payload.user_id,
            license_number=payload.license_number,
            department_id=payload.department_id,
            consultation_fee=payload.consultation_fee or 0.00,
            bio=payload.bio or "",
            qualifications=payload.qualifications or "",
            years_of_experience=payload.years_of_experience or 0,
            is_available_for_telehealth=payload.is_available_for_telehealth if payload.is_available_for_telehealth is not None else True,
            is_active=payload.is_active if payload.is_active is not None else True,
            speciality_ids=payload.speciality_ids,
            primary_speciality_id=payload.primary_speciality_id
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.put("/{doctor_id}", response_model=DoctorPublicSchema, summary="Update doctor profile (Admin only)")
def update_doctor(
    doctor_id: int,
    payload: DoctorProfileUpdateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Updates doctor details (Admin only)."""
    try:
        kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
        return DoctorService.update_doctor(db, doctor_id, **kwargs)
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))


@router.post("/{doctor_id}/specialities", response_model=DoctorPublicSchema, summary="Assign specialities to doctor (Admin only)")
def assign_doctor_specialities(
    doctor_id: int,
    payload: DoctorSpecialityAssignSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Assigns clinical specialities to a doctor."""
    try:
        return DoctorService.assign_specialities(
            db=db,
            doctor_id=doctor_id,
            speciality_ids=payload.speciality_ids,
            primary_speciality_id=payload.primary_speciality_id
        )
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))
