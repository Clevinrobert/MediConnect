"""
Doctor Schedules API Endpoints
REST endpoints for doctor working hours, breaks, holidays, and unavailable periods.
"""

from typing import List
from datetime import time, datetime
from fastapi import APIRouter, Depends, HTTPException, status
from dependencies.auth import require_role
from shared.permissions.rbac import RoleEnum
from shared.services.profile_service import ProfileService
from shared.services.scheduling_service import SchedulingService
from schemas.scheduling import (
    DoctorScheduleSchema,
    DoctorScheduleCreateSchema,
    DoctorBreakSchema,
    DoctorBreakCreateSchema,
    DoctorHolidaySchema,
    DoctorHolidayCreateSchema,
    DoctorUnavailablePeriodSchema,
    DoctorUnavailablePeriodCreateSchema,
)

router = APIRouter(prefix="/doctors/me", tags=["Doctor Scheduling & Availability"])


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


@router.get("/schedules", response_model=List[DoctorScheduleSchema])
def get_my_schedules(current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))):
    """Retrieves authenticated doctor's working shifts."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    return SchedulingService.get_doctor_schedules(profile["id"])


@router.post("/schedules", response_model=DoctorScheduleSchema, status_code=status.HTTP_201_CREATED)
def create_my_schedule(
    payload: DoctorScheduleCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Creates a new weekly working shift for the authenticated doctor."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        sched = SchedulingService.create_or_update_schedule(
            doctor_id=profile["id"],
            weekday=payload.weekday,
            start_time=start_t,
            end_time=end_t,
            slot_duration_minutes=payload.slot_duration_minutes,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until
        )
        return sched
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_schedule(
    schedule_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Deletes a working shift for the authenticated doctor."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    deleted = SchedulingService.delete_schedule(schedule_id, profile["id"])
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found or not owned by doctor.")


@router.get("/breaks", response_model=List[DoctorBreakSchema])
def get_my_breaks(current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))):
    """Retrieves authenticated doctor's scheduled breaks."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    return SchedulingService.get_doctor_breaks(profile["id"])


@router.post("/breaks", response_model=DoctorBreakSchema, status_code=status.HTTP_201_CREATED)
def create_my_break(
    payload: DoctorBreakCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Adds a scheduled break during working hours."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        b = SchedulingService.create_or_update_break(
            doctor_id=profile["id"],
            start_time=start_t,
            end_time=end_t,
            description=payload.description,
            weekday=payload.weekday
        )
        return b
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/breaks/{break_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_break(
    break_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Deletes a scheduled break."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    deleted = SchedulingService.delete_break(break_id, profile["id"])
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found.")


@router.get("/holidays", response_model=List[DoctorHolidaySchema])
def get_my_holidays(current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))):
    """Retrieves declared holidays."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    return SchedulingService.get_doctor_holidays(profile["id"])


@router.post("/holidays", response_model=DoctorHolidaySchema, status_code=status.HTTP_201_CREATED)
def create_my_holiday(
    payload: DoctorHolidayCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Registers a holiday/day off."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    try:
        h = SchedulingService.create_holiday(
            doctor_id=profile["id"],
            holiday_date=payload.holiday_date,
            description=payload.description
        )
        return h
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_holiday(
    holiday_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Deletes a registered holiday."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    deleted = SchedulingService.delete_holiday(holiday_id, profile["id"])
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Holiday not found.")


@router.get("/unavailable-periods", response_model=List[DoctorUnavailablePeriodSchema])
def get_my_unavailable_periods(current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))):
    """Retrieves unavailable intervals."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    return SchedulingService.get_unavailable_periods(profile["id"])


@router.post("/unavailable-periods", response_model=DoctorUnavailablePeriodSchema, status_code=status.HTTP_201_CREATED)
def create_my_unavailable_period(
    payload: DoctorUnavailablePeriodCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """Registers an unavailable time range."""
    profile = ProfileService.get_or_create_doctor_profile(current_user["id"])
    try:
        p = SchedulingService.create_unavailable_period(
            doctor_id=profile["id"],
            start_datetime=payload.start_datetime,
            end_datetime=payload.end_datetime,
            reason=payload.reason,
            user_id=current_user["id"]
        )
        return p
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
