"""
Scheduling and Appointment Schemas
Pydantic data contracts for doctor availability schedules, breaks, holidays,
unavailable periods, appointment booking, and status updates.
"""

from typing import Optional, List
from datetime import date, time, datetime
from pydantic import BaseModel, Field


# -----------------------------------------------------------------------------
# Schedules & Availability Schemas
# -----------------------------------------------------------------------------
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


class DoctorScheduleCreateSchema(BaseModel):
    weekday: int = Field(..., ge=0, le=6, description="0=Monday, 6=Sunday")
    start_time: str = Field(..., description="Format HH:MM (e.g. 09:00)")
    end_time: str = Field(..., description="Format HH:MM (e.g. 17:00)")
    slot_duration_minutes: int = Field(30, ge=5, le=240)
    effective_from: Optional[date] = None
    effective_until: Optional[date] = None


class DoctorBreakSchema(BaseModel):
    id: int
    doctor_id: int
    weekday: Optional[int] = None
    start_time: str
    end_time: str
    description: str
    is_active: bool


class DoctorBreakCreateSchema(BaseModel):
    start_time: str = Field(..., description="Format HH:MM")
    end_time: str = Field(..., description="Format HH:MM")
    description: str = Field("Lunch Break", max_length=100)
    weekday: Optional[int] = Field(None, ge=0, le=6, description="None applies to all active days")


class DoctorHolidaySchema(BaseModel):
    id: int
    doctor_id: int
    holiday_date: str
    description: str


class DoctorHolidayCreateSchema(BaseModel):
    holiday_date: date
    description: str = Field("Day Off", max_length=255)


class DoctorUnavailablePeriodSchema(BaseModel):
    id: int
    doctor_id: int
    start_datetime: str
    end_datetime: str
    reason: str


class DoctorUnavailablePeriodCreateSchema(BaseModel):
    start_datetime: datetime
    end_datetime: datetime
    reason: str = Field("", max_length=255)


class AvailableSlotSchema(BaseModel):
    doctor_id: int
    date: str
    start_time: str
    end_time: str
    slot_duration_minutes: int
    is_telehealth_available: bool


# -----------------------------------------------------------------------------
# Phase 5D: Admin Schedules, Breaks, Holidays & Unavailability Schemas
# -----------------------------------------------------------------------------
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


class AdminBreakCreateSchema(BaseModel):
    doctor_id: int
    start_time: str = Field(..., description="Format HH:MM")
    end_time: str = Field(..., description="Format HH:MM")
    description: str = Field("Lunch Break", max_length=100)
    weekday: Optional[int] = Field(None, ge=0, le=6, description="None applies to all active days")
    effective_from: Optional[date] = None
    effective_until: Optional[date] = None


class AdminHolidayResponseSchema(BaseModel):
    id: Optional[int] = None
    doctor_id: Optional[int] = None
    doctor_name: Optional[str] = None
    department_name: Optional[str] = None
    holiday_date: str
    description: str
    created_count: Optional[int] = None
    hospital_wide: Optional[bool] = None


class AdminHolidayCreateSchema(BaseModel):
    holiday_date: date
    description: str = Field("Hospital Closure / Public Holiday", max_length=255)
    doctor_id: Optional[int] = Field(None, description="Optional doctor ID; if null, declares hospital-wide closure")


class AdminUnavailablePeriodResponseSchema(BaseModel):
    id: int
    doctor_id: int
    doctor_name: Optional[str] = None
    department_name: Optional[str] = None
    start_datetime: str
    end_datetime: str
    reason: str
    created_by_name: Optional[str] = None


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


# -----------------------------------------------------------------------------
# Appointment Schemas
# -----------------------------------------------------------------------------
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
    reason_for_visit: str
    cancellation_reason: Optional[str] = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AppointmentCreateSchema(BaseModel):
    doctor_id: int
    appointment_date: date
    start_time: str = Field(..., description="Format HH:MM (e.g. 10:00)")
    end_time: str = Field(..., description="Format HH:MM (e.g. 10:30)")
    appointment_type: str = Field("IN_PERSON", description="'IN_PERSON' or 'TELEHEALTH'")
    reason_for_visit: str = Field("", description="Reason for clinical visit or symptoms")
    patient_id: Optional[int] = Field(None, description="Optional patient ID if booked by Receptionist/Admin")


class AppointmentRescheduleSchema(BaseModel):
    new_date: date
    new_start_time: str = Field(..., description="Format HH:MM")
    new_end_time: str = Field(..., description="Format HH:MM")
    new_doctor_id: Optional[int] = Field(None, description="Optional new doctor ID if transferring doctor")


class AppointmentCancelSchema(BaseModel):
    reason: str = Field("Cancelled by user", description="Reason for appointment cancellation")
