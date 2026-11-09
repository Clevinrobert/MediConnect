"""
Admin Schedules, Breaks, Holidays & Unavailability API Endpoints
REST endpoints for hospital administrator schedule, break, holiday, and capacity management.
Enforces strict ADMIN RBAC, atomic holiday creation, and non-destructive schedule modifications.
"""

from typing import List, Optional
from datetime import time
from fastapi import APIRouter, Depends, HTTPException, Query, status
from dependencies.auth import require_role
from shared.permissions.rbac import RoleEnum
from shared.services.scheduling_service import SchedulingService
from schemas.profile import StatusToggleSchema
from schemas.scheduling import (
    AdminScheduleResponseSchema,
    AdminScheduleCreateSchema,
    AdminScheduleUpdateSchema,
    AdminBreakResponseSchema,
    AdminBreakCreateSchema,
    AdminHolidayResponseSchema,
    AdminHolidayCreateSchema,
    AdminUnavailablePeriodResponseSchema,
    AdminUnavailablePeriodCreateSchema,
    ScheduleKPISummarySchema,
)

router = APIRouter(prefix="/admin/schedules", tags=["Admin Schedules & Availability"])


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


# -----------------------------------------------------------------------------
# KPI Overview
# -----------------------------------------------------------------------------
@router.get("/kpi", response_model=ScheduleKPISummarySchema)
def get_schedule_kpi(current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))):
    """Retrieves operational capacity metrics across shifts, breaks, holidays, and unavailabilities."""
    return SchedulingService.get_schedule_kpi_summary()


# -----------------------------------------------------------------------------
# Doctor Working Schedules
# -----------------------------------------------------------------------------
@router.get("", response_model=List[AdminScheduleResponseSchema])
def list_admin_schedules(
    doctor_id: Optional[int] = Query(None, description="Filter by doctor profile ID"),
    weekday: Optional[int] = Query(None, ge=0, le=6, description="Filter by weekday (0=Mon, 6=Sun)"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Lists doctor working schedules with filtering for hospital administrators."""
    return SchedulingService.admin_list_schedules(
        doctor_id=doctor_id,
        weekday=weekday,
        is_active=is_active,
        limit=limit,
        offset=offset
    )


@router.post("", response_model=AdminScheduleResponseSchema, status_code=status.HTTP_201_CREATED)
def create_admin_schedule(
    payload: AdminScheduleCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Creates a weekly working shift for a doctor with overlap and parameter validation."""
    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        sched = SchedulingService.create_or_update_schedule(
            doctor_id=payload.doctor_id,
            weekday=payload.weekday,
            start_time=start_t,
            end_time=end_t,
            slot_duration_minutes=payload.slot_duration_minutes,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until,
            is_active=payload.is_active
        )
        return sched
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/{schedule_id}", response_model=AdminScheduleResponseSchema)
def update_admin_schedule(
    schedule_id: int,
    payload: AdminScheduleUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Updates an existing doctor working schedule shift."""
    from apps.core.models import DoctorSchedule
    existing = DoctorSchedule.objects.filter(id=schedule_id).first()
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Schedule shift with ID {schedule_id} not found.")

    start_t = _parse_time_str(payload.start_time) if payload.start_time else existing.start_time
    end_t = _parse_time_str(payload.end_time) if payload.end_time else existing.end_time
    weekday = payload.weekday if payload.weekday is not None else existing.weekday
    duration = payload.slot_duration_minutes if payload.slot_duration_minutes is not None else existing.slot_duration_minutes
    eff_from = payload.effective_from if payload.effective_from is not None else existing.effective_from
    eff_until = payload.effective_until if payload.effective_until is not None else existing.effective_until
    is_act = payload.is_active if payload.is_active is not None else existing.is_active

    try:
        sched = SchedulingService.create_or_update_schedule(
            doctor_id=existing.doctor_id,
            weekday=weekday,
            start_time=start_t,
            end_time=end_t,
            slot_duration_minutes=duration,
            effective_from=eff_from,
            effective_until=eff_until,
            schedule_id=schedule_id,
            is_active=is_act
        )
        return sched
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/{schedule_id}/status", response_model=AdminScheduleResponseSchema)
def toggle_admin_schedule_status(
    schedule_id: int,
    payload: StatusToggleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Activates or deactivates a doctor working schedule shift."""
    try:
        return SchedulingService.toggle_schedule_status(schedule_id, payload.is_active)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_schedule(
    schedule_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Deletes a working shift. Preserves existing booked appointments."""
    deleted = SchedulingService.delete_schedule(schedule_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Schedule shift with ID {schedule_id} not found.")


# -----------------------------------------------------------------------------
# Doctor Breaks
# -----------------------------------------------------------------------------
@router.get("/breaks", response_model=List[AdminBreakResponseSchema])
def list_admin_breaks(
    doctor_id: Optional[int] = Query(None, description="Filter by doctor profile ID"),
    weekday: Optional[int] = Query(None, ge=0, le=6, description="Filter by weekday"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Lists scheduled doctor breaks."""
    return SchedulingService.admin_list_breaks(
        doctor_id=doctor_id,
        weekday=weekday,
        is_active=is_active,
        limit=limit,
        offset=offset
    )


@router.post("/breaks", response_model=AdminBreakResponseSchema, status_code=status.HTTP_201_CREATED)
def create_admin_break(
    payload: AdminBreakCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Creates a scheduled break with working hours and overlap verification."""
    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        b = SchedulingService.create_or_update_break(
            doctor_id=payload.doctor_id,
            start_time=start_t,
            end_time=end_t,
            description=payload.description,
            weekday=payload.weekday,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until
        )
        return b
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/breaks/{break_id}/status", response_model=AdminBreakResponseSchema)
def toggle_admin_break_status(
    break_id: int,
    payload: StatusToggleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Toggles active status of a scheduled break."""
    try:
        return SchedulingService.toggle_break_status(break_id, payload.is_active)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.delete("/breaks/{break_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_break(
    break_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Deletes a scheduled break."""
    deleted = SchedulingService.delete_break(break_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Break with ID {break_id} not found.")


# -----------------------------------------------------------------------------
# Holidays & Hospital Closures
# -----------------------------------------------------------------------------
@router.get("/holidays", response_model=List[AdminHolidayResponseSchema])
def list_admin_holidays(
    doctor_id: Optional[int] = Query(None, description="Filter by doctor profile ID"),
    upcoming_only: bool = Query(False, description="Filter to today or future dates"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Lists registered holidays and hospital closures."""
    return SchedulingService.admin_list_holidays(
        doctor_id=doctor_id,
        upcoming_only=upcoming_only,
        limit=limit,
        offset=offset
    )


@router.post("/holidays", response_model=AdminHolidayResponseSchema, status_code=status.HTTP_201_CREATED)
def create_admin_holiday(
    payload: AdminHolidayCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Declares a hospital-wide closure or specific doctor holiday atomically."""
    try:
        return SchedulingService.create_hospital_holiday(
            holiday_date=payload.holiday_date,
            description=payload.description,
            doctor_id=payload.doctor_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_holiday(
    holiday_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Deletes a registered holiday record."""
    deleted = SchedulingService.delete_holiday_by_id(holiday_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Holiday with ID {holiday_id} not found.")


# -----------------------------------------------------------------------------
# Doctor Unavailable Periods
# -----------------------------------------------------------------------------
@router.get("/unavailable-periods", response_model=List[AdminUnavailablePeriodResponseSchema])
def list_admin_unavailable_periods(
    doctor_id: Optional[int] = Query(None, description="Filter by doctor profile ID"),
    upcoming_only: bool = Query(False, description="Filter to active or future unavailabilities"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Lists declared doctor unavailable time intervals."""
    return SchedulingService.admin_list_unavailable_periods(
        doctor_id=doctor_id,
        upcoming_only=upcoming_only,
        limit=limit,
        offset=offset
    )


@router.post("/unavailable-periods", response_model=AdminUnavailablePeriodResponseSchema, status_code=status.HTTP_201_CREATED)
def create_admin_unavailable_period(
    payload: AdminUnavailablePeriodCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Adds a date-time unavailable block for emergency surgery or leave."""
    try:
        return SchedulingService.create_unavailable_period(
            doctor_id=payload.doctor_id,
            start_datetime=payload.start_datetime,
            end_datetime=payload.end_datetime,
            reason=payload.reason,
            user_id=current_user["id"]
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/unavailable-periods/{period_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_unavailable_period(
    period_id: int,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Deletes an unavailable time period."""
    deleted = SchedulingService.delete_unavailable_period(period_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unavailable period with ID {period_id} not found.")

