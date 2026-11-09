"""
Admin Appointments Schemas
Pydantic contracts for hospital appointment administrative oversight,
search, filtering, pagination, rescheduling, cancellation, and KPI summaries.
"""

from typing import Optional, List, Dict, Any
from datetime import date
from pydantic import BaseModel, Field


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
    reason_for_visit: Optional[str] = None
    cancellation_reason: Optional[str] = ""
    cancelled_by: Optional[str] = None
    cancelled_at: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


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


class AdminAppointmentDetailSchema(AdminAppointmentItemSchema):
    patient_gender: Optional[str] = ""
    patient_blood_group: Optional[str] = ""
    patient_emergency_contact: Optional[str] = ""
    doctor_is_active: bool = True
    doctor_primary_speciality: Optional[str] = ""
    audit_history: List[AdminAppointmentAuditLogSchema] = []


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

