"""
Profile and Clinical Entity Schemas
Pydantic data contracts for Departments, Specialities, Doctor Profiles,
Patient Profiles, and Staff Profiles.
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, EmailStr, Field


# -----------------------------------------------------------------------------
# Department & Speciality Schemas
# -----------------------------------------------------------------------------
class SpecialitySchema(BaseModel):
    id: int
    name: str
    code: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    department_code: Optional[str] = None
    description: Optional[str] = ""
    is_active: bool = True


class SpecialityCreateSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=30)
    department_id: int
    description: Optional[str] = ""


class DepartmentSchema(BaseModel):
    id: int
    name: str
    code: str
    description: Optional[str] = ""
    head_of_department_id: Optional[int] = None
    head_of_department_name: Optional[str] = None
    is_active: bool = True
    speciality_count: int = 0
    created_at: Optional[str] = None


class DepartmentDetailSchema(DepartmentSchema):
    specialities: List[SpecialitySchema] = []


class DepartmentCreateSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=20)
    description: Optional[str] = ""
    head_of_department_id: Optional[int] = None


class DepartmentUpdateSchema(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    code: Optional[str] = Field(None, min_length=2, max_length=20)
    description: Optional[str] = None
    head_of_department_id: Optional[int] = None
    is_active: Optional[bool] = None


class SpecialityUpdateSchema(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    code: Optional[str] = Field(None, min_length=2, max_length=30)
    department_id: Optional[int] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


class StatusToggleSchema(BaseModel):
    is_active: bool


class DoctorDepartmentAssignSchema(BaseModel):
    department_id: Optional[int] = None


class DoctorSpecialitiesAssignSchema(BaseModel):
    speciality_ids: List[int]
    primary_speciality_id: Optional[int] = None



# -----------------------------------------------------------------------------
# Doctor Profile Schemas
# -----------------------------------------------------------------------------
class DoctorPublicSchema(BaseModel):
    id: int
    user_id: int
    username: str
    email: EmailStr
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    license_number: str
    consultation_fee: float
    bio: Optional[str] = ""
    qualifications: Optional[str] = ""
    years_of_experience: int = 0
    is_available_for_telehealth: bool = True
    is_active: bool = True
    specialities: List[SpecialitySchema] = []


class DoctorProfileUpdateSchema(BaseModel):
    license_number: Optional[str] = None
    consultation_fee: Optional[float] = None
    bio: Optional[str] = None
    qualifications: Optional[str] = None
    years_of_experience: Optional[int] = None
    is_available_for_telehealth: Optional[bool] = None
    department_id: Optional[int] = None
    speciality_ids: Optional[List[int]] = None


# -----------------------------------------------------------------------------
# Patient Profile Schemas
# -----------------------------------------------------------------------------
class PatientProfileSchema(BaseModel):
    id: int
    user_id: int
    username: str
    email: EmailStr
    phone: Optional[str] = ""
    date_of_birth: Optional[str] = None
    gender: Optional[str] = ""
    blood_group: Optional[str] = "UNKNOWN"
    emergency_contact_name: Optional[str] = ""
    emergency_contact_phone: Optional[str] = ""
    address: Optional[str] = ""
    medical_history_summary: Optional[str] = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class PatientProfileUpdateSchema(BaseModel):
    phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    address: Optional[str] = None
    medical_history_summary: Optional[str] = None


# -----------------------------------------------------------------------------
# Receptionist Profile Schemas
# -----------------------------------------------------------------------------
class ReceptionistProfileSchema(BaseModel):
    id: int
    user_id: int
    username: str
    email: EmailStr
    staff_id: str
    desk_location: Optional[str] = ""
    shift_details: Optional[str] = ""
    created_at: Optional[str] = None


# -----------------------------------------------------------------------------
# Phase 5C: User & Doctor Administration Schemas
# -----------------------------------------------------------------------------
class AdminUserResponseSchema(BaseModel):
    id: int
    username: str
    email: EmailStr
    phone: Optional[str] = ""
    is_active: bool
    is_verified: bool
    roles: List[str]
    has_patient_profile: bool = False
    has_doctor_profile: bool = False
    has_receptionist_profile: bool = False
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AdminUserCreateSchema(BaseModel):
    username: str = Field(..., min_length=3, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)
    phone: Optional[str] = ""
    roles: List[str] = Field(..., min_length=1)
    is_active: bool = True
    is_verified: bool = True


class AdminUserUpdateSchema(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    roles: Optional[List[str]] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None


class AdminDoctorSpecialityItemSchema(BaseModel):
    id: int
    name: str
    code: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    department_code: Optional[str] = None
    is_primary: bool = False


class AdminDoctorResponseSchema(BaseModel):
    id: int
    user_id: int
    username: str
    email: EmailStr
    phone: Optional[str] = ""
    license_number: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    department_code: Optional[str] = None
    consultation_fee: float
    bio: Optional[str] = ""
    qualifications: Optional[str] = ""
    years_of_experience: int = 0
    is_available_for_telehealth: bool = True
    is_active: bool = True
    primary_speciality_id: Optional[int] = None
    primary_speciality_name: Optional[str] = None
    specialities: List[AdminDoctorSpecialityItemSchema] = []
    created_at: Optional[str] = None


class AdminDoctorCreateSchema(BaseModel):
    username: str = Field(..., min_length=3, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)
    phone: Optional[str] = ""
    license_number: str = Field(..., min_length=2, max_length=100)
    department_id: Optional[int] = None
    speciality_ids: Optional[List[int]] = []
    primary_speciality_id: Optional[int] = None
    consultation_fee: float = Field(0.00, ge=0)
    bio: Optional[str] = ""
    qualifications: Optional[str] = ""
    years_of_experience: int = Field(0, ge=0)
    is_available_for_telehealth: bool = True
    is_active: bool = True


class AdminDoctorUpdateSchema(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    license_number: Optional[str] = None
    department_id: Optional[int] = None
    speciality_ids: Optional[List[int]] = None
    primary_speciality_id: Optional[int] = None
    consultation_fee: Optional[float] = Field(None, ge=0)
    bio: Optional[str] = None
    qualifications: Optional[str] = None
    years_of_experience: Optional[int] = Field(None, ge=0)
    is_available_for_telehealth: Optional[bool] = None
    is_active: Optional[bool] = None

