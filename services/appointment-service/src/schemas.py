"""
Pydantic v2 Schemas for Appointment Service
Provides strict request validation and response serialization contracts for:
- Doctor schedules, breaks, holidays, unavailable periods
- Real-time bookable slot calculations
- Core appointment booking, rescheduling, and cancellations
- Hospital administrative appointment oversight and capacity management
"""

from typing import Optional, List, Dict, Any
from datetime import date, datetime
from pydantic import BaseModel, Field, ConfigDict


# =============================================================================
# Health & Diagnostics Schemas
# =============================================================================

class HealthResponseSchema(BaseModel):
    status: str
    service: str
    version: str


class ReadinessResponseSchema(BaseModel):
    status: str
    service: str
    database: Dict[str, Any]


class StatusToggleSchema(BaseModel):
    is_active: Optional[bool] = Field(None, description="Explicit active flag, or None to toggle")


# =============================================================================
# Schedules & Availability Schemas
# =============================================================================

class DoctorScheduleSchema(BaseModel):
    id: int
    doctor_id: int
    weekday: int
    weekday_name: str
    start_time: str
    end_time: str
    slot_duration_minutes: int
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class DoctorScheduleCreateSchema(BaseModel):
    weekday: int = Field(..., ge=0, le=6, description="0=Monday, 6=Sunday")
    start_time: str = Field(..., description="Format HH:MM (e.g. 09:00)")
    end_time: str = Field(..., description="Format HH:MM (e.g. 17:00)")
    slot_duration_minutes: int = Field(30, ge=5, le=240)
    effective_from: Optional[date] = None
    effective_until: Optional[date] = None


class AdminScheduleResponseSchema(BaseModel):
    id: int
    doctor_id: int
    doctor_name: Optional[str] = None
    doctor_username: Optional[str] = None
    doctor_license: Optional[str] = None
    department_name: Optional[str] = None
    weekday: int
    weekday_name: str
    start_time: str
    end_time: str
    slot_duration_minutes: int
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class AdminScheduleCreateSchema(BaseModel):
    doctor_id: int
    weekday: int = Field(..., ge=0, le=6, description="0=Monday, 6=Sunday")
    start_time: str = Field(..., description="Format HH:MM")
    end_time: str = Field(..., description="Format HH:MM")
    slot_duration_minutes: int = Field(30, ge=5, le=240)
    effective_from: Optional[date] = None
    effective_until: Optional[date] = None
    is_active: bool = True


class AdminScheduleUpdateSchema(BaseModel):
    weekday: Optional[int] = Field(None, ge=0, le=6)
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    slot_duration_minutes: Optional[int] = Field(None, ge=5, le=240)
    effective_from: Optional[date] = None
    effective_until: Optional[date] = None
    is_active: Optional[bool] = None


# =============================================================================
# Breaks Schemas
# =============================================================================

class DoctorBreakSchema(BaseModel):
    id: int
    doctor_id: int
    weekday: Optional[int] = None
    start_time: str
    end_time: str
    description: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class DoctorBreakCreateSchema(BaseModel):
    start_time: str = Field(..., description="Format HH:MM")
    end_time: str = Field(..., description="Format HH:MM")
    description: str = Field("Lunch Break", max_length=100)
    weekday: Optional[int] = Field(None, ge=0, le=6, description="None applies to all active days")


class AdminBreakResponseSchema(BaseModel):
    id: int
    doctor_id: int
    doctor_name: Optional[str] = None
    doctor_username: Optional[str] = None
    department_name: Optional[str] = None
    weekday: Optional[int] = None
    weekday_name: Optional[str] = "Daily"
    start_time: str
    end_time: str
    description: str
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class AdminBreakCreateSchema(BaseModel):
    doctor_id: int
    start_time: str = Field(..., description="Format HH:MM")
    end_time: str = Field(..., description="Format HH:MM")
    description: str = Field("Lunch Break", max_length=100)
    weekday: Optional[int] = Field(None, ge=0, le=6, description="None applies to all active days")
    effective_from: Optional[date] = None
    effective_until: Optional[date] = None


# =============================================================================
# Holidays Schemas
# =============================================================================

class DoctorHolidaySchema(BaseModel):
    id: int
    doctor_id: int
    holiday_date: str
    description: str

    model_config = ConfigDict(from_attributes=True)


class DoctorHolidayCreateSchema(BaseModel):
    holiday_date: date
    description: str = Field("Day Off", max_length=255)


class AdminHolidayResponseSchema(BaseModel):
    id: Optional[int] = None
    doctor_id: Optional[int] = None
    doctor_name: Optional[str] = None
    department_name: Optional[str] = None
    holiday_date: str
    description: str
    created_count: Optional[int] = None
    total_doctors_affected: Optional[int] = None
    hospital_wide: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class AdminHolidayCreateSchema(BaseModel):
    holiday_date: date
    description: str = Field("Hospital Closure / Public Holiday", max_length=255)
    doctor_id: Optional[int] = Field(None, description="Optional doctor ID; if null, declares hospital-wide closure")


# =============================================================================
# Unavailable Periods Schemas
# =============================================================================

class DoctorUnavailablePeriodSchema(BaseModel):
    id: int
    doctor_id: int
    start_datetime: str
    end_datetime: str
    reason: str

    model_config = ConfigDict(from_attributes=True)


class DoctorUnavailablePeriodCreateSchema(BaseModel):
    start_datetime: datetime
    end_datetime: datetime
    reason: str = Field("", max_length=255)


class AdminUnavailablePeriodResponseSchema(BaseModel):
    id: int
    doctor_id: int
    doctor_name: Optional[str] = None
    department_name: Optional[str] = None
    start_datetime: str
    end_datetime: str
    reason: str
    created_by_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AdminUnavailablePeriodCreateSchema(BaseModel):
    doctor_id: int
    start_datetime: datetime
    end_datetime: datetime
    reason: str = Field("", max_length=255)


class ScheduleKPISummarySchema(BaseModel):
    total_weekly_shifts: int
    active_breaks: int
    upcoming_holidays: int
    active_unavailabilities: int
    active_doctors: int


# =============================================================================
# Slot Generation Schemas
# =============================================================================

class AvailableSlotSchema(BaseModel):
    doctor_id: int
    date: str
    start_time: str
    end_time: str
    slot_duration_minutes: int
    is_telehealth_available: bool


# =============================================================================
# Core Appointment Schemas
# =============================================================================

class AppointmentCreateSchema(BaseModel):
    doctor_id: int
    appointment_date: date
    start_time: str = Field(..., description="Format HH:MM (e.g. 10:00)")
    end_time: str = Field(..., description="Format HH:MM (e.g. 10:30)")
    appointment_type: str = Field("IN_PERSON", description="'IN_PERSON' or 'TELEHEALTH'")
    reason_for_visit: str = Field("", description="Reason for clinical visit or symptoms")
    patient_id: Optional[int] = Field(None, description="Optional patient ID if booked by Receptionist/Admin")


class AppointmentResponseSchema(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    patient_email: str
    doctor_id: int
    doctor_name: str
    department_name: str
    appointment_date: str
    start_time: str
    end_time: str
    appointment_type: str
    status: str
    reason_for_visit: Optional[str] = None
    cancellation_reason: Optional[str] = ""
    consultation_id: Optional[int] = None
    consultation_status: Optional[str] = None
    cancelled_by: Optional[str] = None
    cancelled_at: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AppointmentRescheduleSchema(BaseModel):
    new_date: date
    new_start_time: str = Field(..., description="Format HH:MM")
    new_end_time: str = Field(..., description="Format HH:MM")
    new_doctor_id: Optional[int] = Field(None, description="Optional new doctor ID if transferring doctor")


class AppointmentCancelSchema(BaseModel):
    reason: str = Field("Cancelled by user", description="Reason for appointment cancellation")


# =============================================================================
# Administrative Appointment Oversight Schemas
# =============================================================================

class AdminAppointmentItemSchema(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    patient_email: str
    doctor_id: int
    doctor_name: str
    doctor_username: str
    doctor_license: str
    department_id: Optional[int] = None
    department_name: str
    appointment_date: str
    start_time: str
    end_time: str
    appointment_type: str
    status: str
    reason_for_visit: Optional[str] = None  # Strictly masked for operational administrators
    cancellation_reason: Optional[str] = ""
    cancelled_by: Optional[str] = None
    cancelled_at: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AdminAppointmentPageSchema(BaseModel):
    items: List[AdminAppointmentItemSchema]
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminAppointmentAuditLogSchema(BaseModel):
    id: int
    action: str
    actor_username: str
    actor_role: str
    timestamp: str
    outcome: str
    metadata: Dict[str, Any] = {}

    model_config = ConfigDict(from_attributes=True)


class AdminAppointmentDetailSchema(AdminAppointmentItemSchema):
    patient_gender: Optional[str] = ""
    patient_blood_group: Optional[str] = ""
    patient_emergency_contact: Optional[str] = ""
    doctor_is_active: bool = True
    doctor_primary_speciality: Optional[str] = ""
    audit_history: List[AdminAppointmentAuditLogSchema] = []

    model_config = ConfigDict(from_attributes=True)


class AdminAppointmentRescheduleSchema(BaseModel):
    new_date: date
    new_start_time: str = Field(..., description="Format HH:MM (e.g. 14:00)")
    new_end_time: str = Field(..., description="Format HH:MM (e.g. 14:30)")
    new_doctor_id: Optional[int] = Field(None, description="Optional new doctor ID if reassigning doctor")
    reason: Optional[str] = Field("Administrative reschedule", description="Reason for rescheduling")


class AdminAppointmentCancelSchema(BaseModel):
    reason: str = Field(..., min_length=2, description="Mandatory administrative reason for cancellation")


class AdminAppointmentStatusUpdateSchema(BaseModel):
    status: str = Field(..., description="Target status (e.g. CONFIRMED, NO_SHOW, CANCELLED)")
    reason: Optional[str] = Field("", description="Mandatory reason if status is CANCELLED")


class DepartmentCountSchema(BaseModel):
    department_name: str
    count: int


class DoctorDistributionSchema(BaseModel):
    doctor_username: str
    doctor_name: str
    department_name: str
    count: int


class AdminAppointmentKPISchema(BaseModel):
    total_appointments: int
    today_appointments: int
    upcoming_appointments: int
    completed_appointments: int
    cancelled_appointments: int
    pending_appointments: int
    no_show_appointments: int
    cancellation_rate_percentage: float
    department_breakdown: List[DepartmentCountSchema]
    doctor_distribution: List[DoctorDistributionSchema]

