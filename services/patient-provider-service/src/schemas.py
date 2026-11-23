"""
Pydantic v2 Data Transfer Objects & Schemas
Request and response validation models for Patient & Provider Service.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


# -----------------------------------------------------------------------------
# Common / Health Schemas
# -----------------------------------------------------------------------------
class DatabaseStatus(BaseModel):
    connected: bool
    engine: str = "MySQL"
    host: str = "mysql-service"
    port: int = 3306
    database: str = "mediconnect"
    message: str = "Connection established"


class HealthResponse(BaseModel):
    status: str = "healthy"
    timestamp: str
    service: str = "patient-provider-service"
    version: str = "1.0.0"


class ReadinessResponse(BaseModel):
    status: str
    timestamp: str
    service: str = "patient-provider-service"
    database: DatabaseStatus


class StatusToggleSchema(BaseModel):
    is_active: bool


# -----------------------------------------------------------------------------
# Speciality Schemas
# -----------------------------------------------------------------------------
class SpecialitySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    department_id: int
    description: str = ""
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SpecialityCreateSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=30)
    department_id: int
    description: Optional[str] = ""


class SpecialityUpdateSchema(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


# -----------------------------------------------------------------------------
# Department Schemas
# -----------------------------------------------------------------------------
class DepartmentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str = ""
    head_of_department_id: Optional[int] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class DepartmentDetailSchema(DepartmentSchema):
    specialities: List[SpecialitySchema] = []
    head_of_department_name: Optional[str] = None


class DepartmentCreateSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=20)
    description: Optional[str] = ""
    head_of_department_id: Optional[int] = None


class DepartmentUpdateSchema(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None
    head_of_department_id: Optional[int] = None
    is_active: Optional[bool] = None


# -----------------------------------------------------------------------------
# Patient Profile Schemas
# -----------------------------------------------------------------------------
class PatientProfileSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    date_of_birth: Optional[date] = None
    gender: str = ""
    blood_group: str = "UNKNOWN"
    emergency_contact_name: str = ""
    emergency_contact_phone: str = ""
    address: str = ""
    medical_history_summary: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PatientAdministrativeProfileSchema(BaseModel):
    """
    Administrative patient profile for front-desk receptionists and non-clinical staff.
    Strictly excludes confidential medical summaries, allergies, and clinical histories.
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    date_of_birth: Optional[date] = None
    gender: str = ""
    blood_group: str = "UNKNOWN"
    emergency_contact_name: str = ""
    emergency_contact_phone: str = ""
    address: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PatientProfileCreateSchema(BaseModel):
    user_id: int
    date_of_birth: Optional[date] = None
    gender: Optional[str] = ""
    blood_group: Optional[str] = "UNKNOWN"
    emergency_contact_name: Optional[str] = ""
    emergency_contact_phone: Optional[str] = ""
    address: Optional[str] = ""
    medical_history_summary: Optional[str] = ""


class PatientProfileUpdateSchema(BaseModel):
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    address: Optional[str] = None
    medical_history_summary: Optional[str] = None


class PatientListItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    date_of_birth: Optional[date] = None
    gender: str = ""
    blood_group: str = "UNKNOWN"
    emergency_contact_name: str = ""
    emergency_contact_phone: str = ""
    address: str = ""
    created_at: Optional[datetime] = None


class PatientListPageSchema(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    items: List[PatientListItemSchema]


# -----------------------------------------------------------------------------
# Doctor Profile Schemas
# -----------------------------------------------------------------------------
class DoctorSpecialityMappingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    speciality_id: int
    name: str
    code: str
    is_primary: bool = False


class DoctorPublicSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    department_code: Optional[str] = None
    license_number: str
    consultation_fee: Decimal = Decimal("0.00")
    bio: str = ""
    qualifications: str = ""
    years_of_experience: int = 0
    is_available_for_telehealth: bool = True
    is_active: bool = True
    specialities: List[DoctorSpecialityMappingSchema] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class DoctorCreateSchema(BaseModel):
    user_id: int
    license_number: str = Field(..., min_length=3, max_length=100)
    department_id: Optional[int] = None
    consultation_fee: Optional[Decimal] = Decimal("0.00")
    bio: Optional[str] = ""
    qualifications: Optional[str] = ""
    years_of_experience: Optional[int] = 0
    is_available_for_telehealth: Optional[bool] = True
    is_active: Optional[bool] = True
    speciality_ids: Optional[List[int]] = []
    primary_speciality_id: Optional[int] = None


class DoctorProfileUpdateSchema(BaseModel):
    department_id: Optional[int] = None
    consultation_fee: Optional[Decimal] = None
    bio: Optional[str] = None
    qualifications: Optional[str] = None
    years_of_experience: Optional[int] = None
    is_available_for_telehealth: Optional[bool] = None
    is_active: Optional[bool] = None


class DoctorSpecialityAssignSchema(BaseModel):
    speciality_ids: List[int] = Field(..., min_length=1)
    primary_speciality_id: Optional[int] = None


# -----------------------------------------------------------------------------
# Receptionist & Admin Profile Schemas
# -----------------------------------------------------------------------------
class ReceptionistProfileSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    staff_id: str
    desk_location: str = ""
    shift_details: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ReceptionistProfileCreateSchema(BaseModel):
    user_id: int
    staff_id: str = Field(..., min_length=2, max_length=50)
    desk_location: Optional[str] = ""
    shift_details: Optional[str] = ""


class ReceptionistProfileUpdateSchema(BaseModel):
    desk_location: Optional[str] = None
    shift_details: Optional[str] = None


class AdminProfileSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    employee_id: str
    department_access: str = "GLOBAL"
    office_location: str = "Executive Suite 100"
    is_master_admin: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AdminProfileCreateSchema(BaseModel):
    user_id: int
    employee_id: str = Field(..., min_length=2, max_length=50)
    department_access: Optional[str] = "GLOBAL"
    office_location: Optional[str] = "Executive Suite 100"
    is_master_admin: Optional[bool] = True


class AdminProfileUpdateSchema(BaseModel):
    department_access: Optional[str] = None
    office_location: Optional[str] = None
    is_master_admin: Optional[bool] = None
