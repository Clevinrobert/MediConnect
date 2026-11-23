"""
Doctor Slot Generation Engine
Calculates real-time, non-conflicting, bookable appointment slots.
Strictly replicates monolith rules:
- Excludes past slots (for current day).
- Suppresses all slots if doctor is inactive or doctor's assigned department is inactive.
- Suppresses all slots on declared full-day holidays.
- Evaluates active working schedules and effective date boundaries.
- Excludes recurring or day-specific breaks.
- Excludes unavailable date-time intervals.
- Excludes slots overlapping existing active bookings (CONFIRMED, PENDING).
"""

from datetime import datetime, date, time, timedelta
from typing import List, Dict, Any
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session
from ..models import (
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Appointment,
    DoctorProfile
)


class SlotService:
    """Centralized operations for real-time doctor slot calculation."""

    @staticmethod
    def generate_available_slots(db: Session, doctor_id: int, target_date: date) -> List[Dict[str, Any]]:
        """
        Dynamically computes available, non-conflicting appointment slots.
        Returns a list of slot dictionaries.
        """
        today = date.today()
        if target_date < today:
            return []

        doctor = db.execute(
            select(DoctorProfile).where(DoctorProfile.id == doctor_id, DoctorProfile.is_active == True)
        ).scalar_one_or_none()
        if not doctor:
            return []

        # Invariant: If doctor is assigned to an inactive department, no bookable slots are exposed
        if doctor.department and not doctor.department.is_active:
            return []

        # 1. Full-day holiday check
        holiday_exists = db.execute(
            select(DoctorHoliday.id).where(
                DoctorHoliday.doctor_id == doctor_id,
                DoctorHoliday.holiday_date == target_date
            )
        ).scalar_one_or_none()
        if holiday_exists:
            return []

        weekday = target_date.weekday()

        # 2. Fetch applicable working shifts for this weekday
        sched_stmt = (
            select(DoctorSchedule)
            .where(
                DoctorSchedule.doctor_id == doctor_id,
                DoctorSchedule.weekday == weekday,
                DoctorSchedule.is_active == True
            )
        )
        schedules = db.execute(sched_stmt).scalars().all()
        if not schedules:
            return []

        # Filter by effective dates
        valid_schedules = []
        for s in schedules:
            if s.effective_from and target_date < s.effective_from:
                continue
            if s.effective_until and target_date > s.effective_until:
                continue
            valid_schedules.append(s)

        if not valid_schedules:
            return []

        # 3. Fetch breaks applicable to this day (weekday match OR null for daily)
        break_stmt = (
            select(DoctorBreak)
            .where(
                DoctorBreak.doctor_id == doctor_id,
                DoctorBreak.is_active == True,
                or_(DoctorBreak.weekday == weekday, DoctorBreak.weekday.is_(None))
            )
        )
        raw_breaks = db.execute(break_stmt).scalars().all()
        valid_breaks = []
        for b in raw_breaks:
            if b.effective_from and target_date < b.effective_from:
                continue
            if b.effective_until and target_date > b.effective_until:
                continue
            valid_breaks.append(b)

        # 4. Fetch unavailable periods covering target_date
        day_start = datetime.combine(target_date, time.min)
        day_end = datetime.combine(target_date, time.max)
        unavail_stmt = (
            select(DoctorUnavailablePeriod)
            .where(
                DoctorUnavailablePeriod.doctor_id == doctor_id,
                DoctorUnavailablePeriod.start_datetime < day_end,
                DoctorUnavailablePeriod.end_datetime > day_start
            )
        )
        unavailable_periods = db.execute(unavail_stmt).scalars().all()

        # 5. Fetch existing active bookings on target_date
        apt_stmt = (
            select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_date == target_date,
                Appointment.status.in_(["CONFIRMED", "PENDING"])
            )
        )
        active_appointments = db.execute(apt_stmt).scalars().all()

        now = datetime.now()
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
                for b in valid_breaks:
                    if slot_start_time < b.end_time and slot_end_time > b.start_time:
                        is_break = True
                        break
                if is_break:
                    current_start_dt += slot_duration
                    continue

                # Rule C: Check if slot overlaps with any unavailable period
                is_unavailable = False
                for u in unavailable_periods:
                    # Strip timezone info if naive comparison
                    u_start = u.start_datetime.replace(tzinfo=None) if hasattr(u.start_datetime, "tzinfo") and u.start_datetime.tzinfo else u.start_datetime
                    u_end = u.end_datetime.replace(tzinfo=None) if hasattr(u.end_datetime, "tzinfo") and u.end_datetime.tzinfo else u.end_datetime
                    if current_start_dt < u_end and slot_end_dt > u_start:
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

