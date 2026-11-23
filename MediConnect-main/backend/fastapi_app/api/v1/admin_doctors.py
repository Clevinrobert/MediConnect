"""
Admin Doctors API Endpoints
REST endpoints for hospital administrator doctor lifecycle, credentials, and affiliations.
Enforces strict ADMIN RBAC, active department/speciality validation, and non-destructive deactivation.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from dependencies.auth import get_current_user, require_role
from shared.permissions.rbac import RoleEnum
from shared.services.profile_service import ProfileService
from schemas.profile import (
    AdminDoctorResponseSchema,
    AdminDoctorCreateSchema,
    AdminDoctorUpdateSchema,
    StatusToggleSchema,
)

router = APIRouter(prefix="/admin/doctors", tags=["Admin Doctor Management"])


@router.get("", response_model=List[AdminDoctorResponseSchema])
def list_admin_doctors(
    q: Optional[str] = Query(None, description="Search by name, license, qualifications, or bio"),
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    speciality_id: Optional[int] = Query(None, description="Filter by speciality ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    telehealth_only: bool = Query(False, description="Filter only telehealth-enabled doctors"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Lists doctors with administrative and clinical affiliation details.
    Requires ADMIN authority.
    """
    return ProfileService.admin_list_doctors(
        query=q,
        department_id=department_id,
        speciality_id=speciality_id,
        is_active=is_active,
        telehealth_only=telehealth_only,
        limit=limit,
        offset=offset
    )


@router.get("/{doctor_id}", response_model=AdminDoctorResponseSchema)
def get_admin_doctor(
    doctor_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Retrieves full administrative and clinical profile for a specific doctor.
    Requires ADMIN authority.
    """
    doc = ProfileService.get_doctor_profile_by_id(doctor_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Doctor with ID {doctor_id} not found."
        )
    return doc


@router.post("", response_model=AdminDoctorResponseSchema, status_code=status.HTTP_201_CREATED)
def create_admin_doctor(
    payload: AdminDoctorCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Provisions a new doctor account with user identity, doctor profile, department,
    and speciality mappings within an atomic transaction.
    Requires ADMIN authority.
    """
    try:
        created = ProfileService.admin_create_doctor(
            username=payload.username,
            email=payload.email,
            password=payload.password,
            license_number=payload.license_number,
            department_id=payload.department_id,
            speciality_ids=payload.speciality_ids,
            primary_speciality_id=payload.primary_speciality_id,
            consultation_fee=payload.consultation_fee,
            bio=payload.bio or "",
            qualifications=payload.qualifications or "",
            years_of_experience=payload.years_of_experience,
            is_available_for_telehealth=payload.is_available_for_telehealth,
            is_active=payload.is_active,
            phone=payload.phone or "",
            assigned_by_id=current_user["id"]
        )
        return created
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create doctor: {str(e)}"
        )


@router.put("/{doctor_id}", response_model=AdminDoctorResponseSchema)
def update_admin_doctor(
    doctor_id: int,
    payload: AdminDoctorUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Updates doctor credentials, department, specialities, consultation fee, and active state.
    Requires ADMIN authority.
    """
    try:
        updated = ProfileService.admin_update_doctor(
            doctor_id=doctor_id,
            email=payload.email,
            phone=payload.phone,
            license_number=payload.license_number,
            department_id=payload.department_id,
            speciality_ids=payload.speciality_ids,
            primary_speciality_id=payload.primary_speciality_id,
            consultation_fee=payload.consultation_fee,
            bio=payload.bio,
            qualifications=payload.qualifications,
            years_of_experience=payload.years_of_experience,
            is_available_for_telehealth=payload.is_available_for_telehealth,
            is_active=payload.is_active,
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to update doctor: {str(e)}"
        )


@router.patch("/{doctor_id}/status", response_model=AdminDoctorResponseSchema)
def toggle_admin_doctor_status(
    doctor_id: int,
    payload: StatusToggleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Toggles doctor active status and synchronizes underlying user status.
    Deactivating blocks new booking eligibility and slot generation.
    Requires ADMIN authority.
    """
    try:
        updated = ProfileService.toggle_doctor_status(
            doctor_id=doctor_id,
            is_active=payload.is_active
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to update doctor status: {str(e)}"
        )

