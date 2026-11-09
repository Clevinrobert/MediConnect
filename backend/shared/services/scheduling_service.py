"""
Doctor Scheduling & Slot Generation Service
Shared business logic for doctor weekly availability, breaks, holidays,
unavailable periods, and dynamic appointment slot generation.
"""

from datetime import datetime, date, time, timedelta
from typing import List, Dict, Any, Optional
from django.db import transaction
from django.utils import timezone
from django.db.models import Q


class SchedulingService:
    """Centralized operations for doctor availability, schedules, and slot calculation."""

    # -------------------------------------------------------------------------
    # Working Schedules
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_schedules(
        doctor_id: Optional[int] = None,
        weekday: Optional[int] = None,
        is_active: Optional[bool] = None,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists doctor working schedules with filtering for hospital administrators."""
        from apps.core.models import DoctorSchedule
        qs = DoctorSchedule.objects.select_related("doctor__user", "doctor__department").all()
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        if weekday is not None:
            qs = qs.filter(weekday=weekday)
        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        qs = qs.order_by("doctor__user__username", "weekday", "start_time")[offset:offset + limit]
        return [SchedulingService._serialize_schedule(s, include_doctor_details=True) for s in qs]

    @staticmethod
    def get_doctor_schedules(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves active working schedules for a doctor sorted by weekday and start time."""
        from apps.core.models import DoctorSchedule
        schedules = DoctorSchedule.objects.filter(doctor_id=doctor_id, is_active=True).order_by("weekday", "start_time")
        return [SchedulingService._serialize_schedule(s) for s in schedules]

    @staticmethod
    def create_or_update_schedule(
        doctor_id: int,
        weekday: int,
        start_time: time,
        end_time: time,
        slot_duration_minutes: int = 30,
        effective_from: Optional[date] = None,
        effective_until: Optional[date] = None,
        schedule_id: Optional[int] = None,
        is_active: bool = True
    ) -> Dict[str, Any]:
        """
        Creates or updates a working schedule shift for a doctor.
        Executes inside an atomic transaction with row-level locking on the parent DoctorProfile
        to serialize concurrent schedule creation and eliminate TOCTOU race conditions.
        """
        from apps.core.models import DoctorSchedule, DoctorProfile

        if start_time >= end_time:
            raise ValueError("Start time must precede end time.")
        if slot_duration_minutes < 5 or slot_duration_minutes > 240:
            raise ValueError("Slot duration must be between 5 and 240 minutes.")
        if weekday < 0 or weekday > 6:
            raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday).")
        if effective_from and effective_until and effective_from > effective_until:
            raise ValueError("Effective from date cannot be after effective until date.")

        with transaction.atomic():
            # 1. Lock parent DoctorProfile row to serialize concurrent schedule modifications
            doctor = DoctorProfile.objects.select_for_update().filter(id=doctor_id).first()
            if not doctor:
                raise ValueError(f"Doctor with ID {doctor_id} not found.")

            # 2. Lock target schedule row if updating
            sched = None
            if schedule_id:
                sched = DoctorSchedule.objects.select_for_update().filter(id=schedule_id).first()
                if not sched:
                    raise ValueError("Schedule not found.")

            # 3. Check for overlapping working periods on the same weekday for this doctor
            overlap_qs = DoctorSchedule.objects.filter(
                doctor_id=doctor_id,
                weekday=weekday,
                is_active=True,
                start_time__lt=end_time,
                end_time__gt=start_time
            )
            if effective_from:
                overlap_qs = overlap_qs.filter(Q(effective_until__isnull=True) | Q(effective_until__gte=effective_from))
            if effective_until:
                overlap_qs = overlap_qs.filter(Q(effective_from__isnull=True) | Q(effective_from__lte=effective_until))

            if schedule_id:
                overlap_qs = overlap_qs.exclude(id=schedule_id)
            if overlap_qs.exists():
                raise ValueError("Working hours overlap with an existing schedule period on this weekday.")

            # 4. Perform write within the same transaction
            if sched:
                sched.doctor = doctor
                sched.weekday = weekday
                sched.start_time = start_time
                sched.end_time = end_time
                sched.slot_duration_minutes = slot_duration_minutes
                sched.effective_from = effective_from
                sched.effective_until = effective_until
                sched.is_active = is_active
                sched.save()
            else:
                sched = DoctorSchedule.objects.create(
                    doctor=doctor,
                    weekday=weekday,
                    start_time=start_time,
                    end_time=end_time,
                    slot_duration_minutes=slot_duration_minutes,
                    effective_from=effective_from,
                    effective_until=effective_until,
                    is_active=is_active
                )

            return SchedulingService._serialize_schedule(sched, include_doctor_details=True)

    @staticmethod
    def toggle_schedule_status(schedule_id: int, is_active: Optional[bool] = None) -> Dict[str, Any]:
        """Toggles or sets the active status of a working schedule inside an atomic transaction."""
        from apps.core.models import DoctorSchedule, DoctorProfile
        with transaction.atomic():
            sched_ref = DoctorSchedule.objects.filter(id=schedule_id).first()
            if not sched_ref:
                raise ValueError(f"Schedule with ID {schedule_id} not found.")

            # Consistent locking order: parent DoctorProfile first, child DoctorSchedule second
            DoctorProfile.objects.select_for_update().filter(id=sched_ref.doctor_id).first()
            sched = DoctorSchedule.objects.select_for_update().filter(id=schedule_id).first()

            sched.is_active = not sched.is_active if is_active is None else is_active
            sched.save(update_fields=["is_active", "updated_at"])
            return SchedulingService._serialize_schedule(sched, include_doctor_details=True)

    @staticmethod
    def delete_schedule(schedule_id: int, doctor_id: Optional[int] = None) -> bool:
        """Deletes or deactivates a doctor schedule shift."""
        from apps.core.models import DoctorSchedule
        qs = DoctorSchedule.objects.filter(id=schedule_id)
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        deleted_count, _ = qs.delete()
        return deleted_count > 0

    @staticmethod
    def _serialize_schedule(s, include_doctor_details: bool = False) -> Dict[str, Any]:
        from apps.core.models import WEEKDAY_CHOICES
        day_name = dict(WEEKDAY_CHOICES).get(s.weekday, str(s.weekday))
        data = {
            "id": s.id,
            "doctor_id": s.doctor_id,
            "weekday": s.weekday,
            "weekday_name": day_name,
            "start_time": s.start_time.strftime("%H:%M"),
            "end_time": s.end_time.strftime("%H:%M"),
            "slot_duration_minutes": s.slot_duration_minutes,
            "effective_from": s.effective_from.isoformat() if s.effective_from else None,
            "effective_until": s.effective_until.isoformat() if s.effective_until else None,
            "is_active": s.is_active,
        }
        if include_doctor_details and s.doctor:
            doc_user = s.doctor.user
            data["doctor_name"] = f"Dr. {doc_user.username}"
            data["doctor_username"] = doc_user.username
            data["doctor_license"] = s.doctor.license_number
            data["department_name"] = s.doctor.department.name if s.doctor.department else "Unassigned"
        return data

    # -------------------------------------------------------------------------
    # Breaks
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_breaks(
        doctor_id: Optional[int] = None,
        weekday: Optional[int] = None,
        is_active: Optional[bool] = None,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists doctor breaks with filtering for hospital administrators."""
        from apps.core.models import DoctorBreak
        qs = DoctorBreak.objects.select_related("doctor__user", "doctor__department").all()
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        if weekday is not None:
            qs = qs.filter(weekday=weekday)
        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        qs = qs.order_by("doctor__user__username", "weekday", "start_time")[offset:offset + limit]
        return [SchedulingService._serialize_break(b, include_doctor_details=True) for b in qs]

    @staticmethod
    def get_doctor_breaks(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves active breaks for a doctor."""
        from apps.core.models import DoctorBreak
        breaks = DoctorBreak.objects.filter(doctor_id=doctor_id, is_active=True).order_by("weekday", "start_time")
        return [SchedulingService._serialize_break(b) for b in breaks]

    @staticmethod
    def create_or_update_break(
        doctor_id: int,
        start_time: time,
        end_time: time,
        description: str = "Lunch Break",
        weekday: Optional[int] = None,
        effective_from: Optional[date] = None,
        effective_until: Optional[date] = None,
        break_id: Optional[int] = None,
        is_active: bool = True
    ) -> Dict[str, Any]:
        """Creates or updates a scheduled break with working hours and overlap validation."""
        from apps.core.models import DoctorBreak, DoctorProfile, DoctorSchedule

        if start_time >= end_time:
            raise ValueError("Break start time must precede end time.")
        if weekday is not None and (weekday < 0 or weekday > 6):
            raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday).")
        if effective_from and effective_until and effective_from > effective_until:
            raise ValueError("Effective from date cannot be after effective until date.")

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        # Validate that the break falls within the doctor's scheduled working hours
        if weekday is not None:
            sched_qs = DoctorSchedule.objects.filter(
                doctor_id=doctor_id,
                weekday=weekday,
                is_active=True,
                start_time__lte=start_time,
                end_time__gte=end_time
            )
            if effective_from:
                sched_qs = sched_qs.filter(Q(effective_until__isnull=True) | Q(effective_until__gte=effective_from))
            if effective_until:
                sched_qs = sched_qs.filter(Q(effective_from__isnull=True) | Q(effective_from__lte=effective_until))

            if not sched_qs.exists():
                raise ValueError("Break time must fall within doctor's scheduled working hours for this weekday.")
        else:
            # Daily break: check whether doctor has any active schedules that accommodate this break
            has_schedules = DoctorSchedule.objects.filter(doctor_id=doctor_id, is_active=True).exists()
            if has_schedules:
                sched_qs = DoctorSchedule.objects.filter(
                    doctor_id=doctor_id,
                    is_active=True,
                    start_time__lte=start_time,
                    end_time__gte=end_time
                )
                if not sched_qs.exists():
                    raise ValueError("Daily break time must fall within doctor's scheduled working hours.")

        # Check for overlapping breaks for this doctor on the matching weekday
        overlap_breaks = DoctorBreak.objects.filter(
            doctor_id=doctor_id,
            is_active=True,
            start_time__lt=end_time,
            end_time__gt=start_time
        )
        if weekday is not None:
            overlap_breaks = overlap_breaks.filter(Q(weekday=weekday) | Q(weekday__isnull=True))

        if effective_from:
            overlap_breaks = overlap_breaks.filter(Q(effective_until__isnull=True) | Q(effective_until__gte=effective_from))
        if effective_until:
            overlap_breaks = overlap_breaks.filter(Q(effective_from__isnull=True) | Q(effective_from__lte=effective_until))

        if break_id:
            overlap_breaks = overlap_breaks.exclude(id=break_id)

        if overlap_breaks.exists():
            raise ValueError("Break overlaps with an existing scheduled break for this doctor.")

        if break_id:
            b = DoctorBreak.objects.filter(id=break_id).first()
            if not b:
                raise ValueError("Break record not found.")
            b.doctor = doctor
            b.start_time = start_time
            b.end_time = end_time
            b.description = description.strip()
            b.weekday = weekday
            b.effective_from = effective_from
            b.effective_until = effective_until
            b.is_active = is_active
            b.save()
        else:
            b = DoctorBreak.objects.create(
                doctor=doctor,
                start_time=start_time,
                end_time=end_time,
                description=description.strip(),
                weekday=weekday,
                effective_from=effective_from,
                effective_until=effective_until,
                is_active=is_active
            )

        return SchedulingService._serialize_break(b, include_doctor_details=True)

    @staticmethod
    def toggle_break_status(break_id: int, is_active: Optional[bool] = None) -> Dict[str, Any]:
        """Toggles or sets the active status of a scheduled break."""
        from apps.core.models import DoctorBreak
        b = DoctorBreak.objects.select_related("doctor__user", "doctor__department").filter(id=break_id).first()
        if not b:
            raise ValueError(f"Break with ID {break_id} not found.")

        b.is_active = not b.is_active if is_active is None else is_active
        b.save(update_fields=["is_active", "updated_at"])
        return SchedulingService._serialize_break(b, include_doctor_details=True)

    @staticmethod
    def delete_break(break_id: int, doctor_id: Optional[int] = None) -> bool:
        """Removes a doctor break."""
        from apps.core.models import DoctorBreak
        qs = DoctorBreak.objects.filter(id=break_id)
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        deleted_count, _ = qs.delete()
        return deleted_count > 0

    @staticmethod
    def _serialize_break(b, include_doctor_details: bool = False) -> Dict[str, Any]:
        from apps.core.models import WEEKDAY_CHOICES
        day_name = dict(WEEKDAY_CHOICES).get(b.weekday, "Daily") if b.weekday is not None else "Daily"
        data = {
            "id": b.id,
            "doctor_id": b.doctor_id,
            "weekday": b.weekday,
            "weekday_name": day_name,
            "start_time": b.start_time.strftime("%H:%M"),
            "end_time": b.end_time.strftime("%H:%M"),
            "description": b.description,
            "effective_from": b.effective_from.isoformat() if b.effective_from else None,
            "effective_until": b.effective_until.isoformat() if b.effective_until else None,
            "is_active": b.is_active,
        }
        if include_doctor_details and b.doctor:
            doc_user = b.doctor.user
            data["doctor_name"] = f"Dr. {doc_user.username}"
            data["doctor_username"] = doc_user.username
            data["department_name"] = b.doctor.department.name if b.doctor.department else "Unassigned"
        return data

    # -------------------------------------------------------------------------
    # Holidays
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_holidays(
        doctor_id: Optional[int] = None,
        upcoming_only: bool = False,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists declared holidays with doctor and department details."""
        from apps.core.models import DoctorHoliday
        qs = DoctorHoliday.objects.select_related("doctor__user", "doctor__department").all()
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        if upcoming_only:
            today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
            qs = qs.filter(holiday_date__gte=today)

        qs = qs.order_by("holiday_date", "doctor__user__username")[offset:offset + limit]
        return [SchedulingService._serialize_holiday(h) for h in qs]

    @staticmethod
    def get_doctor_holidays(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves declared holidays for a doctor."""
        from apps.core.models import DoctorHoliday
        holidays = DoctorHoliday.objects.filter(doctor_id=doctor_id).order_by("holiday_date")
        return [SchedulingService._serialize_holiday(h) for h in holidays]

    @staticmethod
    def create_hospital_holiday(
        holiday_date: date,
        description: str = "",
        doctor_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Creates a holiday either for a specific doctor or hospital-wide across all active doctors.
        Uses atomic transaction to ensure consistency and prevent duplicate entries.
        """
        from apps.core.models import DoctorHoliday, DoctorProfile

        desc = description.strip() or ("Hospital Closure / Public Holiday" if doctor_id is None else "Day Off")

        with transaction.atomic():
            if doctor_id is not None:
                doctor = DoctorProfile.objects.filter(id=doctor_id).first()
                if not doctor:
                    raise ValueError(f"Doctor with ID {doctor_id} not found.")

                h, created = DoctorHoliday.objects.get_or_create(
                    doctor=doctor,
                    holiday_date=holiday_date,
                    defaults={"description": desc}
                )
                if not created and desc:
                    h.description = desc
                    h.save(update_fields=["description"])

                return {
                    "id": h.id,
                    "doctor_id": h.doctor_id,
                    "holiday_date": h.holiday_date.isoformat(),
                    "description": h.description,
                    "created_count": 1 if created else 0,
                    "hospital_wide": False,
                }
            else:
                active_doctors = DoctorProfile.objects.filter(is_active=True)
                created_count = 0
                for doc in active_doctors:
                    _, created = DoctorHoliday.objects.get_or_create(
                        doctor=doc,
                        holiday_date=holiday_date,
                        defaults={"description": desc}
                    )
                    if created:
                        created_count += 1

                return {
                    "holiday_date": holiday_date.isoformat(),
                    "description": desc,
                    "created_count": created_count,
                    "total_doctors_affected": active_doctors.count(),
                    "hospital_wide": True,
                }

    @staticmethod
    def create_holiday(doctor_id: int, holiday_date: date, description: str = "") -> Dict[str, Any]:
        """Registers a calendar holiday for a single doctor."""
        return SchedulingService.create_hospital_holiday(holiday_date=holiday_date, description=description, doctor_id=doctor_id)

    @staticmethod
    def delete_holiday_by_id(holiday_id: int) -> bool:
        """Removes a registered holiday by its primary key."""
        from apps.core.models import DoctorHoliday
        deleted_count, _ = DoctorHoliday.objects.filter(id=holiday_id).delete()
        return deleted_count > 0

    @staticmethod
    def delete_holiday(holiday_id: int, doctor_id: int) -> bool:
        """Removes a registered holiday for a specific doctor."""
        from apps.core.models import DoctorHoliday
        deleted_count, _ = DoctorHoliday.objects.filter(id=holiday_id, doctor_id=doctor_id).delete()
        return deleted_count > 0

    @staticmethod
    def _serialize_holiday(h) -> Dict[str, Any]:
        data = {
            "id": h.id,
            "doctor_id": h.doctor_id,
            "holiday_date": h.holiday_date.isoformat(),
            "description": h.description,
        }
        if hasattr(h, "doctor") and h.doctor:
            doc_user = h.doctor.user
            data["doctor_name"] = f"Dr. {doc_user.username}"
            data["doctor_username"] = doc_user.username
            data["department_name"] = h.doctor.department.name if h.doctor.department else "Unassigned"
        return data

    # -------------------------------------------------------------------------
    # Unavailable Periods
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_unavailable_periods(
        doctor_id: Optional[int] = None,
        upcoming_only: bool = False,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists unavailable periods with doctor and creator details."""
        from apps.core.models import DoctorUnavailablePeriod
        qs = DoctorUnavailablePeriod.objects.select_related("doctor__user", "doctor__department", "created_by").all()
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        if upcoming_only:
            now = timezone.now()
            qs = qs.filter(end_datetime__gte=now)

        qs = qs.order_by("-start_datetime")[offset:offset + limit]
        return [SchedulingService._serialize_unavailable_period(p) for p in qs]

    @staticmethod
    def get_unavailable_periods(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves unavailable time windows for a doctor."""
        from apps.core.models import DoctorUnavailablePeriod
        periods = DoctorUnavailablePeriod.objects.filter(doctor_id=doctor_id).order_by("start_datetime")
        return [SchedulingService._serialize_unavailable_period(p) for p in periods]

    @staticmethod
    def create_unavailable_period(
        doctor_id: int,
        start_datetime: datetime,
        end_datetime: datetime,
        reason: str = "",
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Adds a specific unavailable date-time block for a doctor with overlap checks."""
        from apps.core.models import DoctorUnavailablePeriod, DoctorProfile

        if start_datetime >= end_datetime:
            raise ValueError("Start datetime must precede end datetime.")

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        # Ensure start_datetime and end_datetime are timezone-aware
        if timezone.is_naive(start_datetime):
            start_datetime = timezone.make_aware(start_datetime)
        if timezone.is_naive(end_datetime):
            end_datetime = timezone.make_aware(end_datetime)

        overlap = DoctorUnavailablePeriod.objects.filter(
            doctor_id=doctor_id,
            start_datetime__lt=end_datetime,
            end_datetime__gt=start_datetime
        )
        if overlap.exists():
            raise ValueError("Unavailable period overlaps with an existing unavailable period for this doctor.")

        period = DoctorUnavailablePeriod.objects.create(
            doctor=doctor,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            reason=reason.strip(),
            created_by_id=user_id
        )
        return SchedulingService._serialize_unavailable_period(period)

    @staticmethod
    def update_unavailable_period(
        period_id: int,
        start_datetime: datetime,
        end_datetime: datetime,
        reason: str = ""
    ) -> Dict[str, Any]:
        """Updates an existing unavailable period with validation."""
        from apps.core.models import DoctorUnavailablePeriod

        if start_datetime >= end_datetime:
            raise ValueError("Start datetime must precede end datetime.")

        period = DoctorUnavailablePeriod.objects.filter(id=period_id).first()
        if not period:
            raise ValueError(f"Unavailable period with ID {period_id} not found.")

        if timezone.is_naive(start_datetime):
            start_datetime = timezone.make_aware(start_datetime)
        if timezone.is_naive(end_datetime):
            end_datetime = timezone.make_aware(end_datetime)

        overlap = DoctorUnavailablePeriod.objects.filter(
            doctor_id=period.doctor_id,
            start_datetime__lt=end_datetime,
            end_datetime__gt=start_datetime
        ).exclude(id=period_id)
        if overlap.exists():
            raise ValueError("Unavailable period overlaps with an existing unavailable period for this doctor.")

        period.start_datetime = start_datetime
        period.end_datetime = end_datetime
        period.reason = reason.strip()
        period.save()
        return SchedulingService._serialize_unavailable_period(period)

    @staticmethod
    def delete_unavailable_period(period_id: int, doctor_id: Optional[int] = None) -> bool:
        """Removes an unavailable time period."""
        from apps.core.models import DoctorUnavailablePeriod
        qs = DoctorUnavailablePeriod.objects.filter(id=period_id)
        if doctor_id is not None:
            qs = qs.filter(doctor_id=doctor_id)
        deleted_count, _ = qs.delete()
        return deleted_count > 0

    @staticmethod
    def _serialize_unavailable_period(p) -> Dict[str, Any]:
        data = {
            "id": p.id,
            "doctor_id": p.doctor_id,
            "start_datetime": p.start_datetime.isoformat(),
            "end_datetime": p.end_datetime.isoformat(),
            "reason": p.reason,
        }
        if hasattr(p, "doctor") and p.doctor:
            doc_user = p.doctor.user
            data["doctor_name"] = f"Dr. {doc_user.username}"
            data["doctor_username"] = doc_user.username
            data["department_name"] = p.doctor.department.name if p.doctor.department else "Unassigned"
        if hasattr(p, "created_by") and p.created_by:
            data["created_by_name"] = p.created_by.username
        else:
            data["created_by_name"] = "System"
        return data

    @staticmethod
    def get_schedule_kpi_summary() -> Dict[str, int]:
        """Computes capacity, shifts, holidays, and break KPI counts for administration."""
        from apps.core.models import DoctorSchedule, DoctorBreak, DoctorHoliday, DoctorUnavailablePeriod, DoctorProfile
        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        now = timezone.now()

        total_shifts = DoctorSchedule.objects.filter(is_active=True).count()
        total_breaks = DoctorBreak.objects.filter(is_active=True).count()
        upcoming_holidays = DoctorHoliday.objects.filter(holiday_date__gte=today).count()
        active_unavailabilities = DoctorUnavailablePeriod.objects.filter(end_datetime__gte=now).count()
        active_doctors = DoctorProfile.objects.filter(is_active=True).count()

        return {
            "total_weekly_shifts": total_shifts,
            "active_breaks": total_breaks,
            "upcoming_holidays": upcoming_holidays,
            "active_unavailabilities": active_unavailabilities,
            "active_doctors": active_doctors,
        }

    # -------------------------------------------------------------------------
    # Available Slot Generation Engine
    # -------------------------------------------------------------------------
    @staticmethod
    def generate_available_slots(doctor_id: int, target_date: date) -> List[Dict[str, Any]]:
        """
        Dynamically computes non-conflicting, bookable appointment slots for a doctor on a specific date.
        Enforces working hours, breaks, full-day holidays, unavailable periods, and existing active appointments.
        Excludes slots in the past.
        """
        from apps.core.models import (
            DoctorSchedule,
            DoctorBreak,
            DoctorHoliday,
            DoctorUnavailablePeriod,
            Appointment,
            DoctorProfile
        )

        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        if target_date < today:
            return []

        doctor = DoctorProfile.objects.filter(id=doctor_id, is_active=True).first()
        if not doctor:
            return []

        # If doctor is assigned to an inactive department, no bookable slots are exposed
        if doctor.department and not doctor.department.is_active:
            return []

        # 1. Full-day holiday check
        if DoctorHoliday.objects.filter(doctor_id=doctor_id, holiday_date=target_date).exists():
            return []

        weekday = target_date.weekday()

        # 2. Fetch applicable working shifts for this weekday
        schedules = DoctorSchedule.objects.filter(
            doctor_id=doctor_id,
            weekday=weekday,
            is_active=True
        )
        if not schedules.exists():
            return []

        # Filter by effective dates if present
        valid_schedules = []
        for s in schedules:
            if s.effective_from and target_date < s.effective_from:
                continue
            if s.effective_until and target_date > s.effective_until:
                continue
            valid_schedules.append(s)

        if not valid_schedules:
            return []

        # 3. Fetch breaks applicable to this day
        breaks = DoctorBreak.objects.filter(
            doctor_id=doctor_id,
            is_active=True
        ).filter(Q(weekday=weekday) | Q(weekday__isnull=True))

        valid_breaks = []
        for b in breaks:
            if b.effective_from and target_date < b.effective_from:
                continue
            if b.effective_until and target_date > b.effective_until:
                continue
            valid_breaks.append(b)
        breaks = valid_breaks

        # 4. Fetch unavailable periods covering target_date
        day_start = timezone.make_aware(datetime.combine(target_date, time.min))
        day_end = timezone.make_aware(datetime.combine(target_date, time.max))
        unavailable_periods = DoctorUnavailablePeriod.objects.filter(
            doctor_id=doctor_id,
            start_datetime__lt=day_end,
            end_datetime__gt=day_start
        )

        # 5. Fetch existing booked active appointments on target_date
        active_appointments = Appointment.objects.filter(
            doctor_id=doctor_id,
            appointment_date=target_date,
            status__in=["CONFIRMED", "PENDING"]
        )

        now = timezone.now()
        now_time = now.time()

        available_slots = []

        for sched in valid_schedules:
            slot_duration = timedelta(minutes=sched.slot_duration_minutes)
            current_start_dt = datetime.combine(target_date, sched.start_time)
            sched_end_dt = datetime.combine(target_date, sched.end_time)

            while current_start_dt + slot_duration <= sched_end_dt:
                slot_end_dt = current_start_dt + slot_duration
                slot_start_time = current_start_dt.time()
                slot_end_time = slot_end_dt.time()

                # Rule A: Skip past slots if target_date is today
                if target_date == today and slot_start_time <= now_time:
                    current_start_dt += slot_duration
                    continue

                # Rule B: Check if slot overlaps with any doctor break
                is_break = False
                for b in breaks:
                    if slot_start_time < b.end_time and slot_end_time > b.start_time:
                        is_break = True
                        break
                if is_break:
                    current_start_dt += slot_duration
                    continue

                # Rule C: Check if slot overlaps with any unavailable period
                slot_start_aware = timezone.make_aware(current_start_dt)
                slot_end_aware = timezone.make_aware(slot_end_dt)
                is_unavailable = False
                for u in unavailable_periods:
                    if slot_start_aware < u.end_datetime and slot_end_aware > u.start_datetime:
                        is_unavailable = True
                        break
                if is_unavailable:
                    current_start_dt += slot_duration
                    continue

                # Rule D: Check if slot overlaps with an active appointment
                is_booked = False
                for apt in active_appointments:
                    if slot_start_time < apt.end_time and slot_end_time > apt.start_time:
                        is_booked = True
                        break
                if is_booked:
                    current_start_dt += slot_duration
                    continue

                # Slot is available
                available_slots.append({
                    "doctor_id": doctor_id,
                    "date": target_date.isoformat(),
                    "start_time": slot_start_time.strftime("%H:%M"),
                    "end_time": slot_end_time.strftime("%H:%M"),
                    "slot_duration_minutes": sched.slot_duration_minutes,
                    "is_telehealth_available": doctor.is_available_for_telehealth,
                })

                current_start_dt += slot_duration

        return available_slots
