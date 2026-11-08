"""
Doctor Scheduling & Slot Generation Service
Shared business logic for doctor weekly availability, breaks, holidays,
unavailable periods, and dynamic appointment slot generation.
"""

from datetime import datetime, date, time, timedelta
from typing import List, Dict, Any, Optional
from django.utils import timezone
from django.db.models import Q


class SchedulingService:
    """Centralized operations for doctor availability, schedules, and slot calculation."""

    # -------------------------------------------------------------------------
    # Working Schedules
    # -------------------------------------------------------------------------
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
        schedule_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Creates or updates a working schedule shift for a doctor."""
        from apps.core.models import DoctorSchedule, DoctorProfile

        if start_time >= end_time:
            raise ValueError("Start time must precede end time.")
        if slot_duration_minutes < 5 or slot_duration_minutes > 240:
            raise ValueError("Slot duration must be between 5 and 240 minutes.")
        if weekday < 0 or weekday > 6:
            raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday).")

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        # Check for overlapping working periods on the same weekday for this doctor
        overlap_qs = DoctorSchedule.objects.filter(
            doctor_id=doctor_id,
            weekday=weekday,
            is_active=True,
            start_time__lt=end_time,
            end_time__gt=start_time
        )
        if schedule_id:
            overlap_qs = overlap_qs.exclude(id=schedule_id)
        if overlap_qs.exists():
            raise ValueError("Working hours overlap with an existing schedule period on this weekday.")

        if schedule_id:
            sched = DoctorSchedule.objects.filter(id=schedule_id, doctor_id=doctor_id).first()
            if not sched:
                raise ValueError("Schedule not found.")
            sched.weekday = weekday
            sched.start_time = start_time
            sched.end_time = end_time
            sched.slot_duration_minutes = slot_duration_minutes
            sched.effective_from = effective_from
            sched.effective_until = effective_until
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
                is_active=True
            )

        return SchedulingService._serialize_schedule(sched)

    @staticmethod
    def delete_schedule(schedule_id: int, doctor_id: int) -> bool:
        """Deletes or deactivates a doctor schedule shift."""
        from apps.core.models import DoctorSchedule
        deleted_count, _ = DoctorSchedule.objects.filter(id=schedule_id, doctor_id=doctor_id).delete()
        return deleted_count > 0

    @staticmethod
    def _serialize_schedule(s) -> Dict[str, Any]:
        from apps.core.models import WEEKDAY_CHOICES
        day_name = dict(WEEKDAY_CHOICES).get(s.weekday, str(s.weekday))
        return {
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

    # -------------------------------------------------------------------------
    # Breaks
    # -------------------------------------------------------------------------
    @staticmethod
    def get_doctor_breaks(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves active breaks for a doctor."""
        from apps.core.models import DoctorBreak
        breaks = DoctorBreak.objects.filter(doctor_id=doctor_id, is_active=True).order_by("weekday", "start_time")
        return [
            {
                "id": b.id,
                "doctor_id": b.doctor_id,
                "weekday": b.weekday,
                "start_time": b.start_time.strftime("%H:%M"),
                "end_time": b.end_time.strftime("%H:%M"),
                "description": b.description,
                "is_active": b.is_active,
            }
            for b in breaks
        ]

    @staticmethod
    def create_or_update_break(
        doctor_id: int,
        start_time: time,
        end_time: time,
        description: str = "Lunch Break",
        weekday: Optional[int] = None,
        break_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Creates or updates a scheduled break."""
        from apps.core.models import DoctorBreak, DoctorProfile

        if start_time >= end_time:
            raise ValueError("Break start time must precede end time.")
        if weekday is not None and (weekday < 0 or weekday > 6):
            raise ValueError("Weekday must be between 0 and 6.")

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        if break_id:
            b = DoctorBreak.objects.filter(id=break_id, doctor_id=doctor_id).first()
            if not b:
                raise ValueError("Break record not found.")
            b.start_time = start_time
            b.end_time = end_time
            b.description = description.strip()
            b.weekday = weekday
            b.save()
        else:
            b = DoctorBreak.objects.create(
                doctor=doctor,
                start_time=start_time,
                end_time=end_time,
                description=description.strip(),
                weekday=weekday,
                is_active=True
            )

        return {
            "id": b.id,
            "doctor_id": b.doctor_id,
            "weekday": b.weekday,
            "start_time": b.start_time.strftime("%H:%M"),
            "end_time": b.end_time.strftime("%H:%M"),
            "description": b.description,
            "is_active": b.is_active,
        }

    @staticmethod
    def delete_break(break_id: int, doctor_id: int) -> bool:
        """Removes a doctor break."""
        from apps.core.models import DoctorBreak
        deleted_count, _ = DoctorBreak.objects.filter(id=break_id, doctor_id=doctor_id).delete()
        return deleted_count > 0

    # -------------------------------------------------------------------------
    # Holidays
    # -------------------------------------------------------------------------
    @staticmethod
    def get_doctor_holidays(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves declared holidays for a doctor."""
        from apps.core.models import DoctorHoliday
        holidays = DoctorHoliday.objects.filter(doctor_id=doctor_id).order_by("holiday_date")
        return [
            {
                "id": h.id,
                "doctor_id": h.doctor_id,
                "holiday_date": h.holiday_date.isoformat(),
                "description": h.description,
            }
            for h in holidays
        ]

    @staticmethod
    def create_holiday(doctor_id: int, holiday_date: date, description: str = "") -> Dict[str, Any]:
        """Registers a calendar holiday for a doctor."""
        from apps.core.models import DoctorHoliday, DoctorProfile
        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        h, created = DoctorHoliday.objects.get_or_create(
            doctor=doctor,
            holiday_date=holiday_date,
            defaults={"description": description.strip() or "Day Off"}
        )
        if not created and description:
            h.description = description.strip()
            h.save()

        return {
            "id": h.id,
            "doctor_id": h.doctor_id,
            "holiday_date": h.holiday_date.isoformat(),
            "description": h.description,
        }

    @staticmethod
    def delete_holiday(holiday_id: int, doctor_id: int) -> bool:
        """Removes a registered holiday."""
        from apps.core.models import DoctorHoliday
        deleted_count, _ = DoctorHoliday.objects.filter(id=holiday_id, doctor_id=doctor_id).delete()
        return deleted_count > 0

    # -------------------------------------------------------------------------
    # Unavailable Periods
    # -------------------------------------------------------------------------
    @staticmethod
    def get_unavailable_periods(doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves unavailable time windows for a doctor."""
        from apps.core.models import DoctorUnavailablePeriod
        periods = DoctorUnavailablePeriod.objects.filter(doctor_id=doctor_id).order_by("start_datetime")
        return [
            {
                "id": p.id,
                "doctor_id": p.doctor_id,
                "start_datetime": p.start_datetime.isoformat(),
                "end_datetime": p.end_datetime.isoformat(),
                "reason": p.reason,
            }
            for p in periods
        ]

    @staticmethod
    def create_unavailable_period(
        doctor_id: int,
        start_datetime: datetime,
        end_datetime: datetime,
        reason: str = "",
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Adds a specific unavailable date-time block for a doctor."""
        from apps.core.models import DoctorUnavailablePeriod, DoctorProfile

        if start_datetime >= end_datetime:
            raise ValueError("Start datetime must precede end datetime.")

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        period = DoctorUnavailablePeriod.objects.create(
            doctor=doctor,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            reason=reason.strip(),
            created_by_id=user_id
        )
        return {
            "id": period.id,
            "doctor_id": period.doctor_id,
            "start_datetime": period.start_datetime.isoformat(),
            "end_datetime": period.end_datetime.isoformat(),
            "reason": period.reason,
        }

    @staticmethod
    def delete_unavailable_period(period_id: int, doctor_id: int) -> bool:
        """Removes an unavailable time period."""
        from apps.core.models import DoctorUnavailablePeriod
        deleted_count, _ = DoctorUnavailablePeriod.objects.filter(id=period_id, doctor_id=doctor_id).delete()
        return deleted_count > 0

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
