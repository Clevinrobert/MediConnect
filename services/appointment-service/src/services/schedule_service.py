"""
Doctor Scheduling & Capacity Management Service
Business logic for doctor weekly working shifts, breaks, single and hospital-wide holidays,
unavailable intervals, capacity KPIs, and non-destructive schedule administration.
"""

from datetime import datetime, date, time
from typing import List, Dict, Any, Optional
from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.orm import Session
from ..models import (
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    DoctorProfile,
    User,
    Department
)
from .concurrency import retry_on_deadlock

WEEKDAY_NAMES = {
    0: "Monday",
    1: "Tuesday",
    2: "Wednesday",
    3: "Thursday",
    4: "Friday",
    5: "Saturday",
    6: "Sunday",
}


class ScheduleService:
    """Centralized operations for doctor availability, schedules, breaks, and holidays."""

    # -------------------------------------------------------------------------
    # Working Schedules
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_schedules(
        db: Session,
        doctor_id: Optional[int] = None,
        weekday: Optional[int] = None,
        is_active: Optional[bool] = None,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists doctor working schedules with filtering for hospital administrators."""
        stmt = (
            select(DoctorSchedule)
            .order_by(DoctorSchedule.doctor_id, DoctorSchedule.weekday, DoctorSchedule.start_time)
        )
        if doctor_id is not None:
            stmt = stmt.where(DoctorSchedule.doctor_id == doctor_id)
        if weekday is not None:
            stmt = stmt.where(DoctorSchedule.weekday == weekday)
        if is_active is not None:
            stmt = stmt.where(DoctorSchedule.is_active == is_active)

        schedules = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
        return [ScheduleService._serialize_schedule(s, include_doctor_details=True) for s in schedules]

    @staticmethod
    def get_doctor_schedules(db: Session, doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves active working schedules for a doctor sorted by weekday and start time."""
        stmt = (
            select(DoctorSchedule)
            .where(DoctorSchedule.doctor_id == doctor_id, DoctorSchedule.is_active == True)
            .order_by(DoctorSchedule.weekday, DoctorSchedule.start_time)
        )
        schedules = db.execute(stmt).scalars().all()
        return [ScheduleService._serialize_schedule(s) for s in schedules]

    @staticmethod
    @retry_on_deadlock(max_retries=3)
    def create_or_update_schedule(
        db: Session,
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
        Executes inside an atomic transaction with row-level locking on the parent DoctorProfile.
        """
        if start_time >= end_time:
            raise ValueError("Start time must precede end time.")
        if slot_duration_minutes < 5 or slot_duration_minutes > 240:
            raise ValueError("Slot duration must be between 5 and 240 minutes.")
        if weekday < 0 or weekday > 6:
            raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday).")
        if effective_from and effective_until and effective_from > effective_until:
            raise ValueError("Effective from date cannot be after effective until date.")

        with db.begin_nested() if db.in_transaction() else db.begin():
            # 1. Lock parent DoctorProfile row to serialize concurrent schedule modifications
            doctor = db.execute(
                select(DoctorProfile).where(DoctorProfile.id == doctor_id).with_for_update()
            ).scalar_one_or_none()
            if not doctor:
                raise ValueError(f"Doctor with ID {doctor_id} not found.")

            # 2. Lock target schedule row if updating
            sched = None
            if schedule_id:
                sched = db.execute(
                    select(DoctorSchedule).where(DoctorSchedule.id == schedule_id).with_for_update()
                ).scalar_one_or_none()
                if not sched:
                    raise ValueError("Schedule not found.")

            # 3. Check for overlapping working periods on the same weekday for this doctor
            overlap_stmt = (
                select(DoctorSchedule.id)
                .where(
                    DoctorSchedule.doctor_id == doctor_id,
                    DoctorSchedule.weekday == weekday,
                    DoctorSchedule.is_active == True,
                    DoctorSchedule.start_time < end_time,
                    DoctorSchedule.end_time > start_time
                )
            )
            if effective_from:
                overlap_stmt = overlap_stmt.where(or_(DoctorSchedule.effective_until.is_(None), DoctorSchedule.effective_until >= effective_from))
            if effective_until:
                overlap_stmt = overlap_stmt.where(or_(DoctorSchedule.effective_from.is_(None), DoctorSchedule.effective_from <= effective_until))

            if schedule_id:
                overlap_stmt = overlap_stmt.where(DoctorSchedule.id != schedule_id)

            overlap_exists = db.execute(overlap_stmt).scalar_one_or_none()
            if overlap_exists:
                raise ValueError("Working hours overlap with an existing schedule period on this weekday.")

            # 4. Perform write within the same transaction
            if sched:
                sched.doctor_id = doctor_id
                sched.weekday = weekday
                sched.start_time = start_time
                sched.end_time = end_time
                sched.slot_duration_minutes = slot_duration_minutes
                sched.effective_from = effective_from
                sched.effective_until = effective_until
                sched.is_active = is_active
            else:
                sched = DoctorSchedule(
                    doctor_id=doctor_id,
                    weekday=weekday,
                    start_time=start_time,
                    end_time=end_time,
                    slot_duration_minutes=slot_duration_minutes,
                    effective_from=effective_from,
                    effective_until=effective_until,
                    is_active=is_active
                )
                db.add(sched)

            db.flush()
            return ScheduleService._serialize_schedule(sched, include_doctor_details=True)

    @staticmethod
    def toggle_schedule_status(db: Session, schedule_id: int, is_active: Optional[bool] = None) -> Dict[str, Any]:
        """Toggles or sets the active status of a working schedule inside an atomic transaction."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            sched_ref = db.execute(
                select(DoctorSchedule).where(DoctorSchedule.id == schedule_id)
            ).scalar_one_or_none()
            if not sched_ref:
                raise ValueError(f"Schedule with ID {schedule_id} not found.")

            # Consistent lock order: parent DoctorProfile first, child DoctorSchedule second
            db.execute(select(DoctorProfile).where(DoctorProfile.id == sched_ref.doctor_id).with_for_update())
            sched = db.execute(select(DoctorSchedule).where(DoctorSchedule.id == schedule_id).with_for_update()).scalar_one_or_none()

            sched.is_active = not sched.is_active if is_active is None else is_active
            db.flush()
            return ScheduleService._serialize_schedule(sched, include_doctor_details=True)

    @staticmethod
    def delete_schedule(db: Session, schedule_id: int, doctor_id: Optional[int] = None) -> bool:
        """Deletes or deactivates a doctor schedule shift."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            stmt = select(DoctorSchedule).where(DoctorSchedule.id == schedule_id)
            if doctor_id is not None:
                stmt = stmt.where(DoctorSchedule.doctor_id == doctor_id)
            sched = db.execute(stmt).scalar_one_or_none()
            if not sched:
                return False
            db.delete(sched)
            db.flush()
            return True

    @staticmethod
    def _serialize_schedule(s: DoctorSchedule, include_doctor_details: bool = False) -> Dict[str, Any]:
        day_name = WEEKDAY_NAMES.get(s.weekday, str(s.weekday))
        data = {
            "id": s.id,
            "doctor_id": s.doctor_id,
            "weekday": s.weekday,
            "weekday_name": day_name,
            "start_time": s.start_time.strftime("%H:%M") if hasattr(s.start_time, "strftime") else str(s.start_time)[:5],
            "end_time": s.end_time.strftime("%H:%M") if hasattr(s.end_time, "strftime") else str(s.end_time)[:5],
            "slot_duration_minutes": s.slot_duration_minutes,
            "effective_from": s.effective_from.isoformat() if s.effective_from else None,
            "effective_until": s.effective_until.isoformat() if s.effective_until else None,
            "is_active": s.is_active,
        }
        doc = getattr(s, "doctor", None)
        if include_doctor_details and doc:
            doc_user = getattr(doc, "user", None)
            u_name = doc_user.username if doc_user else "Unknown"
            data["doctor_name"] = f"Dr. {u_name}"
            data["doctor_username"] = u_name
            data["doctor_license"] = getattr(doc, "license_number", "")
            dept = getattr(doc, "department", None)
            data["department_name"] = dept.name if dept else "Unassigned"
        elif include_doctor_details:
            data["doctor_name"] = f"Doctor #{s.doctor_id}"
            data["doctor_username"] = f"doctor_{s.doctor_id}"
            data["doctor_license"] = ""
            data["department_name"] = "General Practice"
        return data

    # -------------------------------------------------------------------------
    # Breaks
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_breaks(
        db: Session,
        doctor_id: Optional[int] = None,
        weekday: Optional[int] = None,
        is_active: Optional[bool] = None,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists doctor breaks with filtering for hospital administrators."""
        stmt = (
            select(DoctorBreak)
            .order_by(DoctorBreak.doctor_id, DoctorBreak.weekday, DoctorBreak.start_time)
        )
        if doctor_id is not None:
            stmt = stmt.where(DoctorBreak.doctor_id == doctor_id)
        if weekday is not None:
            stmt = stmt.where(DoctorBreak.weekday == weekday)
        if is_active is not None:
            stmt = stmt.where(DoctorBreak.is_active == is_active)

        breaks = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
        return [ScheduleService._serialize_break(b, include_doctor_details=True) for b in breaks]

    @staticmethod
    def get_doctor_breaks(db: Session, doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves active breaks for a doctor."""
        stmt = (
            select(DoctorBreak)
            .where(DoctorBreak.doctor_id == doctor_id, DoctorBreak.is_active == True)
            .order_by(DoctorBreak.weekday, DoctorBreak.start_time)
        )
        breaks = db.execute(stmt).scalars().all()
        return [ScheduleService._serialize_break(b) for b in breaks]

    @staticmethod
    def create_or_update_break(
        db: Session,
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
        if start_time >= end_time:
            raise ValueError("Break start time must precede end time.")
        if weekday is not None and (weekday < 0 or weekday > 6):
            raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday).")
        if effective_from and effective_until and effective_from > effective_until:
            raise ValueError("Effective from date cannot be after effective until date.")

        with db.begin_nested() if db.in_transaction() else db.begin():
            doctor = db.execute(
                select(DoctorProfile).where(DoctorProfile.id == doctor_id)
            ).scalar_one_or_none()
            if not doctor:
                raise ValueError(f"Doctor with ID {doctor_id} not found.")

            # Validate that the break falls within the doctor's scheduled working hours
            if weekday is not None:
                sched_stmt = (
                    select(DoctorSchedule.id)
                    .where(
                        DoctorSchedule.doctor_id == doctor_id,
                        DoctorSchedule.weekday == weekday,
                        DoctorSchedule.is_active == True,
                        DoctorSchedule.start_time <= start_time,
                        DoctorSchedule.end_time >= end_time
                    )
                )
                if effective_from:
                    sched_stmt = sched_stmt.where(or_(DoctorSchedule.effective_until.is_(None), DoctorSchedule.effective_until >= effective_from))
                if effective_until:
                    sched_stmt = sched_stmt.where(or_(DoctorSchedule.effective_from.is_(None), DoctorSchedule.effective_from <= effective_until))

                has_sched = db.execute(sched_stmt).scalar_one_or_none()
                if not has_sched:
                    raise ValueError("Break time must fall within doctor's scheduled working hours for this weekday.")
            else:
                has_any = db.execute(
                    select(DoctorSchedule.id).where(DoctorSchedule.doctor_id == doctor_id, DoctorSchedule.is_active == True)
                ).scalar_one_or_none()
                if has_any:
                    sched_stmt = (
                        select(DoctorSchedule.id)
                        .where(
                            DoctorSchedule.doctor_id == doctor_id,
                            DoctorSchedule.is_active == True,
                            DoctorSchedule.start_time <= start_time,
                            DoctorSchedule.end_time >= end_time
                        )
                    )
                    has_fit = db.execute(sched_stmt).scalar_one_or_none()
                    if not has_fit:
                        raise ValueError("Daily break time must fall within doctor's scheduled working hours.")

            # Check for overlapping breaks for this doctor
            overlap_stmt = (
                select(DoctorBreak.id)
                .where(
                    DoctorBreak.doctor_id == doctor_id,
                    DoctorBreak.is_active == True,
                    DoctorBreak.start_time < end_time,
                    DoctorBreak.end_time > start_time
                )
            )
            if weekday is not None:
                overlap_stmt = overlap_stmt.where(or_(DoctorBreak.weekday == weekday, DoctorBreak.weekday.is_(None)))

            if effective_from:
                overlap_stmt = overlap_stmt.where(or_(DoctorBreak.effective_until.is_(None), DoctorBreak.effective_until >= effective_from))
            if effective_until:
                overlap_stmt = overlap_stmt.where(or_(DoctorBreak.effective_from.is_(None), DoctorBreak.effective_from <= effective_until))

            if break_id:
                overlap_stmt = overlap_stmt.where(DoctorBreak.id != break_id)

            overlap_break = db.execute(overlap_stmt).scalar_one_or_none()
            if overlap_break:
                raise ValueError("Break overlaps with an existing scheduled break for this doctor.")

            if break_id:
                b = db.execute(select(DoctorBreak).where(DoctorBreak.id == break_id)).scalar_one_or_none()
                if not b:
                    raise ValueError("Break record not found.")
                b.doctor_id = doctor_id
                b.start_time = start_time
                b.end_time = end_time
                b.description = description.strip()
                b.weekday = weekday
                b.effective_from = effective_from
                b.effective_until = effective_until
                b.is_active = is_active
            else:
                b = DoctorBreak(
                    doctor_id=doctor_id,
                    start_time=start_time,
                    end_time=end_time,
                    description=description.strip(),
                    weekday=weekday,
                    effective_from=effective_from,
                    effective_until=effective_until,
                    is_active=is_active
                )
                db.add(b)

            db.flush()
            return ScheduleService._serialize_break(b, include_doctor_details=True)

    @staticmethod
    def toggle_break_status(db: Session, break_id: int, is_active: Optional[bool] = None) -> Dict[str, Any]:
        """Toggles or sets the active status of a scheduled break."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            b = db.execute(select(DoctorBreak).where(DoctorBreak.id == break_id)).scalar_one_or_none()
            if not b:
                raise ValueError(f"Break with ID {break_id} not found.")

            b.is_active = not b.is_active if is_active is None else is_active
            db.flush()
            return ScheduleService._serialize_break(b, include_doctor_details=True)

    @staticmethod
    def delete_break(db: Session, break_id: int, doctor_id: Optional[int] = None) -> bool:
        """Removes a doctor break."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            stmt = select(DoctorBreak).where(DoctorBreak.id == break_id)
            if doctor_id is not None:
                stmt = stmt.where(DoctorBreak.doctor_id == doctor_id)
            b = db.execute(stmt).scalar_one_or_none()
            if not b:
                return False
            db.delete(b)
            db.flush()
            return True

    @staticmethod
    def _serialize_break(b: DoctorBreak, include_doctor_details: bool = False) -> Dict[str, Any]:
        day_name = WEEKDAY_NAMES.get(b.weekday, "Daily") if b.weekday is not None else "Daily"
        data = {
            "id": b.id,
            "doctor_id": b.doctor_id,
            "weekday": b.weekday,
            "weekday_name": day_name,
            "start_time": b.start_time.strftime("%H:%M") if hasattr(b.start_time, "strftime") else str(b.start_time)[:5],
            "end_time": b.end_time.strftime("%H:%M") if hasattr(b.end_time, "strftime") else str(b.end_time)[:5],
            "description": b.description,
            "effective_from": b.effective_from.isoformat() if b.effective_from else None,
            "effective_until": b.effective_until.isoformat() if b.effective_until else None,
            "is_active": b.is_active,
        }
        doc = getattr(b, "doctor", None)
        if include_doctor_details and doc:
            doc_user = getattr(doc, "user", None)
            u_name = doc_user.username if doc_user else "Unknown"
            data["doctor_name"] = f"Dr. {u_name}"
            data["doctor_username"] = u_name
            dept = getattr(doc, "department", None)
            data["department_name"] = dept.name if dept else "Unassigned"
        elif include_doctor_details:
            data["doctor_name"] = f"Doctor #{b.doctor_id}"
            data["doctor_username"] = f"doctor_{b.doctor_id}"
            data["department_name"] = "General Practice"
        return data

    # -------------------------------------------------------------------------
    # Holidays
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_holidays(
        db: Session,
        doctor_id: Optional[int] = None,
        upcoming_only: bool = False,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists declared holidays with doctor and department details."""
        stmt = (
            select(DoctorHoliday)
            .order_by(DoctorHoliday.holiday_date, DoctorHoliday.doctor_id)
        )
        if doctor_id is not None:
            stmt = stmt.where(DoctorHoliday.doctor_id == doctor_id)
        if upcoming_only:
            today = date.today()
            stmt = stmt.where(DoctorHoliday.holiday_date >= today)

        holidays = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
        return [ScheduleService._serialize_holiday(h) for h in holidays]

    @staticmethod
    def get_doctor_holidays(db: Session, doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves declared holidays for a doctor."""
        stmt = (
            select(DoctorHoliday)
            .where(DoctorHoliday.doctor_id == doctor_id)
            .order_by(DoctorHoliday.holiday_date)
        )
        holidays = db.execute(stmt).scalars().all()
        return [ScheduleService._serialize_holiday(h) for h in holidays]

    @staticmethod
    def create_hospital_holiday(
        db: Session,
        holiday_date: date,
        description: str = "",
        doctor_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Creates a holiday either for a specific doctor or hospital-wide across all active doctors.
        Uses atomic transaction to ensure consistency and prevent duplicate entries.
        """
        desc_text = description.strip() or ("Hospital Closure / Public Holiday" if doctor_id is None else "Day Off")

        with db.begin_nested() if db.in_transaction() else db.begin():
            if doctor_id is not None:
                doctor = db.execute(
                    select(DoctorProfile).where(DoctorProfile.id == doctor_id)
                ).scalar_one_or_none()
                if not doctor:
                    raise ValueError(f"Doctor with ID {doctor_id} not found.")

                existing = db.execute(
                    select(DoctorHoliday).where(DoctorHoliday.doctor_id == doctor_id, DoctorHoliday.holiday_date == holiday_date)
                ).scalar_one_or_none()

                created = False
                if existing:
                    existing.description = desc_text
                    h = existing
                else:
                    h = DoctorHoliday(doctor_id=doctor_id, holiday_date=holiday_date, description=desc_text)
                    db.add(h)
                    created = True

                db.flush()
                return {
                    "id": h.id,
                    "doctor_id": h.doctor_id,
                    "holiday_date": h.holiday_date.isoformat(),
                    "description": h.description,
                    "created_count": 1 if created else 0,
                    "hospital_wide": False,
                }
            else:
                active_doctors = db.execute(
                    select(DoctorProfile).where(DoctorProfile.is_active == True)
                ).scalars().all()

                created_count = 0
                for doc in active_doctors:
                    existing = db.execute(
                        select(DoctorHoliday.id).where(DoctorHoliday.doctor_id == doc.id, DoctorHoliday.holiday_date == holiday_date)
                    ).scalar_one_or_none()
                    if not existing:
                        h = DoctorHoliday(doctor_id=doc.id, holiday_date=holiday_date, description=desc_text)
                        db.add(h)
                        created_count += 1

                db.flush()
                return {
                    "holiday_date": holiday_date.isoformat(),
                    "description": desc_text,
                    "created_count": created_count,
                    "total_doctors_affected": len(active_doctors),
                    "hospital_wide": True,
                }

    @staticmethod
    def create_holiday(db: Session, doctor_id: int, holiday_date: date, description: str = "") -> Dict[str, Any]:
        """Registers a calendar holiday for a single doctor."""
        return ScheduleService.create_hospital_holiday(db, holiday_date=holiday_date, description=description, doctor_id=doctor_id)

    @staticmethod
    def delete_holiday_by_id(db: Session, holiday_id: int) -> bool:
        """Removes a registered holiday by its primary key."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            h = db.execute(select(DoctorHoliday).where(DoctorHoliday.id == holiday_id)).scalar_one_or_none()
            if not h:
                return False
            db.delete(h)
            db.flush()
            return True

    @staticmethod
    def delete_holiday(db: Session, holiday_id: int, doctor_id: int) -> bool:
        """Removes a registered holiday for a specific doctor."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            h = db.execute(
                select(DoctorHoliday).where(DoctorHoliday.id == holiday_id, DoctorHoliday.doctor_id == doctor_id)
            ).scalar_one_or_none()
            if not h:
                return False
            db.delete(h)
            db.flush()
            return True

    @staticmethod
    def _serialize_holiday(h: DoctorHoliday) -> Dict[str, Any]:
        data = {
            "id": h.id,
            "doctor_id": h.doctor_id,
            "holiday_date": h.holiday_date.isoformat(),
            "description": h.description,
        }
        doc = getattr(h, "doctor", None)
        if doc:
            doc_user = getattr(doc, "user", None)
            u_name = doc_user.username if doc_user else "Unknown"
            data["doctor_name"] = f"Dr. {u_name}"
            data["doctor_username"] = u_name
            dept = getattr(doc, "department", None)
            data["department_name"] = dept.name if dept else "Unassigned"
        else:
            data["doctor_name"] = f"Doctor #{h.doctor_id}" if h.doctor_id else "All Doctors"
            data["doctor_username"] = f"doctor_{h.doctor_id}" if h.doctor_id else "all"
            data["department_name"] = "General Practice"
        return data

    # -------------------------------------------------------------------------
    # Unavailable Periods
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_unavailable_periods(
        db: Session,
        doctor_id: Optional[int] = None,
        upcoming_only: bool = False,
        limit: int = 200,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists unavailable periods with doctor and creator details."""
        stmt = (
            select(DoctorUnavailablePeriod)
            .order_by(desc(DoctorUnavailablePeriod.start_datetime))
        )
        if doctor_id is not None:
            stmt = stmt.where(DoctorUnavailablePeriod.doctor_id == doctor_id)
        if upcoming_only:
            now = datetime.now()
            stmt = stmt.where(DoctorUnavailablePeriod.end_datetime >= now)

        periods = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
        return [ScheduleService._serialize_unavailable_period(p) for p in periods]

    @staticmethod
    def get_unavailable_periods(db: Session, doctor_id: int) -> List[Dict[str, Any]]:
        """Retrieves unavailable time windows for a doctor."""
        stmt = (
            select(DoctorUnavailablePeriod)
            .where(DoctorUnavailablePeriod.doctor_id == doctor_id)
            .order_by(DoctorUnavailablePeriod.start_datetime)
        )
        periods = db.execute(stmt).scalars().all()
        return [ScheduleService._serialize_unavailable_period(p) for p in periods]

    @staticmethod
    def create_unavailable_period(
        db: Session,
        doctor_id: int,
        start_datetime: datetime,
        end_datetime: datetime,
        reason: str = "",
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Adds a specific unavailable date-time block for a doctor with overlap checks."""
        if start_datetime >= end_datetime:
            raise ValueError("Start datetime must precede end datetime.")

        with db.begin_nested() if db.in_transaction() else db.begin():
            doctor = db.execute(
                select(DoctorProfile).where(DoctorProfile.id == doctor_id)
            ).scalar_one_or_none()
            if not doctor:
                raise ValueError(f"Doctor with ID {doctor_id} not found.")

            overlap = db.execute(
                select(DoctorUnavailablePeriod.id)
                .where(
                    DoctorUnavailablePeriod.doctor_id == doctor_id,
                    DoctorUnavailablePeriod.start_datetime < end_datetime,
                    DoctorUnavailablePeriod.end_datetime > start_datetime
                )
            ).scalar_one_or_none()
            if overlap:
                raise ValueError("Unavailable period overlaps with an existing unavailable period for this doctor.")

            period = DoctorUnavailablePeriod(
                doctor_id=doctor_id,
                start_datetime=start_datetime,
                end_datetime=end_datetime,
                reason=reason.strip(),
                created_by_id=user_id
            )
            db.add(period)
            db.flush()
            return ScheduleService._serialize_unavailable_period(period)

    @staticmethod
    def update_unavailable_period(
        db: Session,
        period_id: int,
        start_datetime: datetime,
        end_datetime: datetime,
        reason: str = ""
    ) -> Dict[str, Any]:
        """Updates an existing unavailable period with validation."""
        if start_datetime >= end_datetime:
            raise ValueError("Start datetime must precede end datetime.")

        with db.begin_nested() if db.in_transaction() else db.begin():
            period = db.execute(
                select(DoctorUnavailablePeriod).where(DoctorUnavailablePeriod.id == period_id)
            ).scalar_one_or_none()
            if not period:
                raise ValueError(f"Unavailable period with ID {period_id} not found.")

            overlap = db.execute(
                select(DoctorUnavailablePeriod.id)
                .where(
                    DoctorUnavailablePeriod.doctor_id == period.doctor_id,
                    DoctorUnavailablePeriod.start_datetime < end_datetime,
                    DoctorUnavailablePeriod.end_datetime > start_datetime,
                    DoctorUnavailablePeriod.id != period_id
                )
            ).scalar_one_or_none()
            if overlap:
                raise ValueError("Unavailable period overlaps with an existing unavailable period for this doctor.")

            period.start_datetime = start_datetime
            period.end_datetime = end_datetime
            period.reason = reason.strip()
            db.flush()
            return ScheduleService._serialize_unavailable_period(period)

    @staticmethod
    def delete_unavailable_period(db: Session, period_id: int, doctor_id: Optional[int] = None) -> bool:
        """Removes an unavailable time period."""
        with db.begin_nested() if db.in_transaction() else db.begin():
            stmt = select(DoctorUnavailablePeriod).where(DoctorUnavailablePeriod.id == period_id)
            if doctor_id is not None:
                stmt = stmt.where(DoctorUnavailablePeriod.doctor_id == doctor_id)
            period = db.execute(stmt).scalar_one_or_none()
            if not period:
                return False
            db.delete(period)
            db.flush()
            return True

    @staticmethod
    def _serialize_unavailable_period(p: DoctorUnavailablePeriod) -> Dict[str, Any]:
        data = {
            "id": p.id,
            "doctor_id": p.doctor_id,
            "start_datetime": p.start_datetime.isoformat(),
            "end_datetime": p.end_datetime.isoformat(),
            "reason": p.reason,
        }
        doc = getattr(p, "doctor", None)
        if doc:
            doc_user = getattr(doc, "user", None)
            u_name = doc_user.username if doc_user else "Unknown"
            data["doctor_name"] = f"Dr. {u_name}"
            data["doctor_username"] = u_name
            dept = getattr(doc, "department", None)
            data["department_name"] = dept.name if dept else "Unassigned"
        else:
            data["doctor_name"] = f"Doctor #{p.doctor_id}"
            data["doctor_username"] = f"doctor_{p.doctor_id}"
            data["department_name"] = "General Practice"
        if hasattr(p, "created_by") and p.created_by:
            data["created_by_name"] = p.created_by.username
        else:
            data["created_by_name"] = "System"
        return data

    @staticmethod
    def get_schedule_kpi_summary(db: Session) -> Dict[str, int]:
        """Computes capacity, shifts, holidays, and break KPI counts for administration."""
        today = date.today()
        now = datetime.now()

        total_shifts = db.execute(select(func.count(DoctorSchedule.id)).where(DoctorSchedule.is_active == True)).scalar() or 0
        total_breaks = db.execute(select(func.count(DoctorBreak.id)).where(DoctorBreak.is_active == True)).scalar() or 0
        upcoming_holidays = db.execute(select(func.count(DoctorHoliday.id)).where(DoctorHoliday.holiday_date >= today)).scalar() or 0
        active_unavailabilities = db.execute(select(func.count(DoctorUnavailablePeriod.id)).where(DoctorUnavailablePeriod.end_datetime >= now)).scalar() or 0
        try:
            active_doctors = db.execute(select(func.count(DoctorProfile.id)).where(DoctorProfile.is_active == True)).scalar() or 0
        except Exception:
            active_doctors = db.execute(select(func.count(func.distinct(DoctorSchedule.doctor_id))).where(DoctorSchedule.is_active == True)).scalar() or 0

        return {
            "total_weekly_shifts": total_shifts,
            "active_breaks": total_breaks,
            "upcoming_holidays": upcoming_holidays,
            "active_unavailabilities": active_unavailabilities,
            "active_doctors": active_doctors,
        }

