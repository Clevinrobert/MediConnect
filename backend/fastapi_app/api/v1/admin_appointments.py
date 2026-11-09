"""
Admin Appointments API Endpoints
REST endpoints for hospital administrators to oversee and manage hospital-wide appointments.
Enforces strict ADMIN RBAC, multi-criteria filtering, pagination, clinical privacy masking,
atomic rescheduling, cancellation, and status state machine transitions.
"""

from typing import Optional
from datetime import date, time
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from dependencies.auth import require_role
from shared.permissions.rbac import RoleEnum
from shared.services.appointment_service import AppointmentService, AppointmentConflictError
from schemas.admin_appointments import (
    AdminAppointmentItemSchema,
    AdminAppointmentPageSchema,
    AdminAppointmentDetailSchema,
    AdminAppointmentRescheduleSchema,
    AdminAppointmentCancelSchema,
    AdminAppointmentStatusUpdateSchema,
    AdminAppointmentKPISchema,
)

router = APIRouter(prefix="/admin/appointments", tags=["Admin Appointments"])


def _parse_time_str(val: str) -> time:
    """Parses HH:MM string into datetime.time object."""
    try:
        parts = val.strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid time format '{val}'. Expected 'HH:MM'."
        )


def _get_client_ip(request: Request) -> Optional[str]:
    """Extracts client IP address safely from request headers."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


# -----------------------------------------------------------------------------
# 1. Operational KPI Overview
# -----------------------------------------------------------------------------
@router.get("/kpi", response_model=AdminAppointmentKPISchema)
def get_admin_appointment_kpi(
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Retrieves live hospital-wide appointment metrics, department breakdown, and doctor volume."""
    return AppointmentService.get_appointment_kpi_summary()


# -----------------------------------------------------------------------------
# 2. Master Appointment List (Paginated & Filtered)
# -----------------------------------------------------------------------------
@router.get("", response_model=AdminAppointmentPageSchema)
def list_admin_appointments(
    q: Optional[str] = Query(None, description="Search patient username/email or doctor username/license"),
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    doctor_id: Optional[int] = Query(None, description="Filter by doctor profile ID"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by appointment status"),
    appointment_type: Optional[str] = Query(None, description="Filter by type (IN_PERSON, TELEHEALTH)"),
    date_from: Optional[date] = Query(None, description="Filter appointments from this date"),
    date_to: Optional[date] = Query(None, description="Filter appointments through this date"),
    date_preset: Optional[str] = Query(None, description="Filter preset ('today', 'upcoming', 'past')"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(25, ge=1, le=100, description="Items per page"),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Lists hospital-wide appointments with multi-criteria search, filtering, and pagination.
    Enforces clinical privacy by masking sensitive consultation notes and reasons for visit.
    """
    return AppointmentService.admin_list_appointments(
        search_query=q,
        department_id=department_id,
        doctor_id=doctor_id,
        status=status_filter,
        appointment_type=appointment_type,
        date_from=date_from,
        date_to=date_to,
        date_preset=date_preset,
        page=page,
        page_size=page_size
    )


# -----------------------------------------------------------------------------
# 3. Appointment Detail View
# -----------------------------------------------------------------------------
@router.get("/{appointment_id}", response_model=AdminAppointmentDetailSchema)
def get_admin_appointment_detail(
    appointment_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Retrieves comprehensive administrative logistics for a single appointment.
    Clinical notes, diagnoses, and prescription contents are strictly masked for administrators.
    """
    detail = AppointmentService.admin_get_appointment_detail(appointment_id)
    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment with ID {appointment_id} not found."
        )
    return detail


# -----------------------------------------------------------------------------
# 4. Administrative Rescheduling
# -----------------------------------------------------------------------------
@router.post("/{appointment_id}/reschedule", response_model=AdminAppointmentItemSchema)
def reschedule_admin_appointment(
    appointment_id: int,
    payload: AdminAppointmentRescheduleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Reschedules an active appointment with row-level concurrency locking.
    Validates working hours, breaks, holidays, unavailable periods, and destination slot availability.
    """
    start_t = _parse_time_str(payload.new_start_time)
    end_t = _parse_time_str(payload.new_end_time)

    try:
        updated = AppointmentService.reschedule_appointment(
            appointment_id=appointment_id,
            new_date=payload.new_date,
            new_start_time=start_t,
            new_end_time=end_t,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", [RoleEnum.ADMIN.value]),
            new_doctor_id=payload.new_doctor_id
        )
        return updated
    except AppointmentConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# -----------------------------------------------------------------------------
# 5. Administrative Cancellation
# -----------------------------------------------------------------------------
@router.post("/{appointment_id}/cancel", response_model=AdminAppointmentItemSchema)
def cancel_admin_appointment(
    appointment_id: int,
    payload: AdminAppointmentCancelSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Cancels an appointment, recording the administrator ID, timestamp, and mandatory reason.
    Releases the appointment slot immediately.
    """
    try:
        cancelled = AppointmentService.cancel_appointment(
            appointment_id=appointment_id,
            reason=payload.reason,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", [RoleEnum.ADMIN.value])
        )
        return cancelled
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# -----------------------------------------------------------------------------
# 6. Status State Machine Transition
# -----------------------------------------------------------------------------
@router.patch("/{appointment_id}/status", response_model=AdminAppointmentItemSchema)
def update_admin_appointment_status(
    appointment_id: int,
    payload: AdminAppointmentStatusUpdateSchema,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """
    Transitions appointment status according to the permitted administrative state machine.
    Admins can confirm pending appointments or record no-shows, but cannot set IN_PROGRESS or COMPLETED.
    """
    client_ip = _get_client_ip(request)
    try:
        updated = AppointmentService.admin_update_status(
            appointment_id=appointment_id,
            new_status=payload.status,
            reason=payload.reason or "",
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", [RoleEnum.ADMIN.value]),
            ip_address=client_ip
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

