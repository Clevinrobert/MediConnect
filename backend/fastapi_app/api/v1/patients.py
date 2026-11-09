"""
Patients API Endpoints
REST endpoints for patient profile management, demographics, registration,
appointment history, and confidential medical summary records.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime, date
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field

from dependencies.auth import get_current_user, require_role
from django.core.exceptions import PermissionDenied, ValidationError
from shared.permissions.rbac import RoleEnum
from shared.services.patient_service import PatientService
from shared.services.profile_service import ProfileService
from schemas.profile import (
    PatientProfileSchema,
    PatientProfileUpdateSchema,
)

router = APIRouter(tags=["Patients"])


class PatientListItemSchema(BaseModel):
    id: int
    user_id: int
    username: str
    email: str
    phone: Optional[str] = ""
    date_of_birth: Optional[str] = None
    gender: Optional[str] = ""
    blood_group: Optional[str] = "UNKNOWN"
    emergency_contact_name: Optional[str] = ""
    emergency_contact_phone: Optional[str] = ""
    address: Optional[str] = ""
    is_active: bool
    appointment_count: int = 0
    created_at: Optional[str] = None


class PatientListPageSchema(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    items: List[PatientListItemSchema]


class PatientRegisterSchema(BaseModel):
    username: str = Field(..., min_length=3, max_length=150)
    email: EmailStr
    password: Optional[str] = None
    phone: Optional[str] = ""
    date_of_birth: Optional[str] = None
    gender: Optional[str] = ""
    blood_group: Optional[str] = "UNKNOWN"
    emergency_contact_name: Optional[str] = ""
    emergency_contact_phone: Optional[str] = ""
    address: Optional[str] = ""
    medical_history_summary: Optional[str] = ""


class PatientAdminUpdateSchema(BaseModel):
    phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    address: Optional[str] = None
    medical_history_summary: Optional[str] = None
    is_active: Optional[bool] = None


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


@router.get("/patients", response_model=PatientListPageSchema)
def list_patients(
    q: Optional[str] = Query(None, description="Search by name, email, phone, or ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(require_role([
        RoleEnum.ADMIN.value,
        RoleEnum.RECEPTIONIST.value,
        RoleEnum.DOCTOR.value
    ]))
):
    """Lists registered hospital patients with multi-criteria search and pagination."""
    try:
        res = PatientService.list_patients(
            search_query=q,
            is_active=is_active,
            page=page,
            page_size=page_size
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/patients", status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: PatientRegisterSchema,
    request: Request,
    current_user: dict = Depends(require_role([
        RoleEnum.ADMIN.value,
        RoleEnum.RECEPTIONIST.value
    ]))
):
    """Registers a new patient profile with user account and role provisioning."""
    dob = None
    if payload.date_of_birth:
        try:
            dob = datetime.strptime(payload.date_of_birth, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date_of_birth format (YYYY-MM-DD)")

    client_ip = request.client.host if request.client else None
    try:
        result = PatientService.register_patient(
            username=payload.username,
            email=payload.email,
            password=payload.password,
            phone=payload.phone or "",
            date_of_birth=dob,
            gender=payload.gender or "",
            blood_group=payload.blood_group or "UNKNOWN",
            emergency_contact_name=payload.emergency_contact_name or "",
            emergency_contact_phone=payload.emergency_contact_phone or "",
            address=payload.address or "",
            medical_history_summary=payload.medical_history_summary or "",
            creator_id=current_user["id"],
            client_ip=client_ip
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/patients/{patient_id}")
def get_patient_detail(
    patient_id: int,
    current_user: dict = Depends(get_current_user)
):
    """
    Retrieves full patient profile.
    Clinical notes are masked unless requesting user is DOCTOR or the patient themselves.
    """
    try:
        detail = PatientService.get_patient_detail(
            patient_id=patient_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", [])
        )
        return detail
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.put("/patients/{patient_id}")
def update_patient_detail(
    patient_id: int,
    payload: PatientAdminUpdateSchema,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """Updates patient demographics and confidential baseline medical history."""
    dob = None
    if payload.date_of_birth:
        try:
            dob = datetime.strptime(payload.date_of_birth, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date_of_birth format (YYYY-MM-DD)")

    client_ip = request.client.host if request.client else None
    try:
        updated = PatientService.update_patient_profile(
            patient_id=patient_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            phone=payload.phone,
            date_of_birth=dob,
            gender=payload.gender,
            blood_group=payload.blood_group,
            emergency_contact_name=payload.emergency_contact_name,
            emergency_contact_phone=payload.emergency_contact_phone,
            address=payload.address,
            medical_history_summary=payload.medical_history_summary,
            is_active=payload.is_active,
            client_ip=client_ip
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/patients/{patient_id}/appointments")
def get_patient_appointments(
    patient_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    """Retrieves appointment history for a patient."""
    try:
        apts = PatientService.get_patient_appointments(
            patient_id=patient_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            page=page,
            page_size=page_size
        )
        return apts
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/patients/{patient_id}/medical-records")
def get_patient_medical_records(
    patient_id: int,
    current_user: dict = Depends(get_current_user)
):
    """
    Authoritative patient medical records overview.
    Clinical notes are masked for Admin and Receptionist. Full records for Doctor and self.
    """
    try:
        records = PatientService.get_patient_medical_records(
            patient_id=patient_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", [])
        )
        return records
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
