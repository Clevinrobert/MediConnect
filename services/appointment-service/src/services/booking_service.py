"""
Appointment Booking & Lifecycle Service
Atomic booking engine, double-booking prevention, row-level locking concurrency,
rescheduling, cancellations, administrative oversight, and KPI aggregation.
"""

from datetime import datetime, date, time
from typing import Optional, Dict, Any, List
from sqlalchemy import select, and_, or_, func, desc
from sqlalchemy.orm import Session
from ..models import (
    DoctorProfile,
    PatientProfile,
    Appointment,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    ClinicalAuditLog,
    User,
    Department
)
from .concurrency import AppointmentConflictError, retry_on_deadlock
from ..security import RoleEnum, has_role


class BookingService:
    """Centralized atomic booking engine and lifecycle operations for hospital appointments."""

    @staticmethod
    def _validate_appointment_access(
        apt: Appointment,
        requesting_user_id: int,
        user_roles: List[str],
        db: Optional[Session] = None
    ) -> None:
        """Enforces that the user is the owning patient, assigned doctor, receptionist, or admin."""
        if has_role(user_roles, [RoleEnum.ADMIN.value, RoleEnum.RECEPTIONIST.value]):
            return

        is_patient = (
            apt.patient_id == requesting_user_id
            or (getattr(apt, "patient", None) and getattr(apt.patient, "user_id", None) == requesting_user_id)
        )
        is_doctor = (
            apt.doctor_id == requesting_user_id
            or (getattr(apt, "doctor", None) and getattr(apt.doctor, "user_id", None) == requesting_user_id)
        )

        if not is_patient and RoleEnum.PATIENT.value in user_roles and db is not None:
            try:
                pat = db.execute(select(PatientProfile).where(PatientProfile.user_id == requesting_user_id)).scalar_one_or_none()
                if pat and pat.id == apt.patient_id:
                    is_patient = True
            except Exception:
                pass

        if not is_doctor and RoleEnum.DOCTOR.value in user_roles and db is not None:
            try:
                doc = db.execute(select(DoctorProfile).where(DoctorProfile.user_id == requesting_user_id)).scalar_one_or_none()
                if doc and doc.id == apt.doctor_id:
                    is_doctor = True
            except Exception:
                pass

        if not (is_patient or is_doctor):
            raise PermissionDeniedError("Access Denied: You do not have permission to view or modify this appointment.")

    @staticmethod
    def _serialize_appointment(
        a: Appointment,
        is_admin_operational: bool = False,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """Serializes Appointment model into dictionary conforming to API schema."""
        doc = getattr(a, "doctor", None)
        if not doc and db is not None:
            try:
                doc = db.execute(select(DoctorProfile).where(DoctorProfile.id == a.doctor_id)).scalar_one_or_none()
            except Exception:
                doc = None

        dept = getattr(doc, "department", None) if doc else None
        if doc and not dept and getattr(doc, "department_id", None) and db is not None:
            try:
                dept = db.execute(select(Department).where(Department.id == doc.department_id)).scalar_one_or_none()
            except Exception:
                dept = None
        dept_name = dept.name if dept else "General"
        department_id = getattr(doc, "department_id", None) if doc else None

        consultation_id = None
        consultation_status = None
        if not is_admin_operational and getattr(a, "consultation", None):
            consultation_id = a.consultation.id
            consultation_status = a.consultation.status

        pat = getattr(a, "patient", None)
        if not pat and db is not None:
            try:
                pat = db.execute(select(PatientProfile).where(PatientProfile.id == a.patient_id)).scalar_one_or_none()
            except Exception:
                pat = None

        pat_user = getattr(pat, "user", None) if pat else None
        if pat and not pat_user and getattr(pat, "user_id", None) and db is not None:
            try:
                pat_user = db.execute(select(User).where(User.id == pat.user_id)).scalar_one_or_none()
            except Exception:
                pat_user = None

        patient_username = pat_user.username if pat_user else f"Patient #{a.patient_id}"
        patient_email = pat_user.email if pat_user else ""

        doc_user = getattr(doc, "user", None) if doc else None
        if doc and not doc_user and getattr(doc, "user_id", None) and db is not None:
            try:
                doc_user = db.execute(select(User).where(User.id == doc.user_id)).scalar_one_or_none()
            except Exception:
                doc_user = None

        doctor_username = doc_user.username if doc_user else f"Doctor #{a.doctor_id}"
        doctor_name = f"Dr. {doctor_username}" if doc_user else f"Doctor #{a.doctor_id}"
        doctor_license = getattr(doc, "license_number", "") if doc else ""

        cancelled_by_obj = getattr(a, "cancelled_by", None)
        cancelled_by_user = getattr(cancelled_by_obj, "username", None) if cancelled_by_obj else (str(a.cancelled_by_id) if a.cancelled_by_id else None)

        created_by_obj = getattr(a, "created_by", None)
        created_by_user = getattr(created_by_obj, "username", None) if created_by_obj else (str(a.created_by_id) if a.created_by_id else None)

        return {
            "id": a.id,
            "patient_id": a.patient_id,
            "patient_name": patient_username,
            "patient_email": patient_email,
            "doctor_id": a.doctor_id,
            "doctor_name": doctor_name,
            "doctor_username": doctor_username,
            "doctor_license": doctor_license,
            "department_id": department_id,
            "department_name": dept_name,
            "appointment_date": a.appointment_date.isoformat(),
            "start_time": a.start_time.strftime("%H:%M"),
            "end_time": a.end_time.strftime("%H:%M"),
            "appointment_type": a.appointment_type,
            "status": a.status,
            "consultation_id": consultation_id,
            "consultation_status": consultation_status,
            "reason_for_visit": None if is_admin_operational else (a.reason_for_visit or ""),
            "cancellation_reason": a.cancellation_reason or "",
            "cancelled_by": cancelled_by_user,
            "cancelled_at": a.cancelled_at.isoformat() if a.cancelled_at else None,
            "created_by": created_by_user,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }

    @staticmethod
    @retry_on_deadlock(max_retries=3)
    def book_appointment(
        db: Session,
        patient_id: int,
        doctor_id: int,
        appointment_date: date,
        start_time: time,
        end_time: time,
        appointment_type: str = "IN_PERSON",
        reason_for_visit: str = "",
        created_by_user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Atomically books an appointment with row-level locking to guarantee no double-booking.
        Re-validates working hours, breaks, holidays, and conflicting bookings inside the transaction.
        """
        if start_time >= end_time:
            raise ValueError("Appointment start time must precede end time.")

        today = date.today()
        if appointment_date < today:
            raise ValueError("Appointments cannot be booked for past dates.")

        valid_types = ["IN_PERSON", "TELEHEALTH"]
        if appointment_type not in valid_types:
            raise ValueError(f"Invalid appointment type '{appointment_type}'. Valid: {valid_types}")

        # CRITICAL CONCURRENCY & INTEGRITY BOUNDARY:
        # Wrap entire validation and creation inside an atomic transaction with row locking.
        with db.begin_nested() if db.in_transaction() else db.begin():
            # 1. Lock doctor profile row to serialize concurrent slot bookings for the same doctor
            doctor = db.execute(
                select(DoctorProfile)
                .where(DoctorProfile.id == doctor_id, DoctorProfile.is_active == True)
                .with_for_update()
            ).scalar_one_or_none()
            if not doctor:
                raise ValueError(f"Doctor with ID {doctor_id} is not found or inactive.")

            # Reject new booking if the doctor's assigned department is inactive
            if doctor.department and not doctor.department.is_active:
                raise ValueError(
                    f"Cannot book appointment: Attending doctor's assigned department '{doctor.department.name}' is currently inactive."
                )

            patient = db.execute(
                select(PatientProfile).where(PatientProfile.id == patient_id)
            ).scalar_one_or_none()
            if not patient:
                raise ValueError(f"Patient with ID {patient_id} not found.")

            # 2. Check if doctor is on holiday
            holiday_exists = db.execute(
                select(DoctorHoliday.id).where(
                    DoctorHoliday.doctor_id == doctor_id,
                    DoctorHoliday.holiday_date == appointment_date
                )
            ).scalar_one_or_none()
            if holiday_exists:
                raise AppointmentConflictError("The doctor is scheduled on holiday on this date.")

            # 3. Check if doctor is available on this weekday
            weekday = appointment_date.weekday()
            sched_stmt = (
                select(DoctorSchedule)
                .where(
                    DoctorSchedule.doctor_id == doctor_id,
                    DoctorSchedule.weekday == weekday,
                    DoctorSchedule.is_active == True,
                    DoctorSchedule.start_time <= start_time,
                    DoctorSchedule.end_time >= end_time,
                    or_(DoctorSchedule.effective_from.is_(None), DoctorSchedule.effective_from <= appointment_date),
                    or_(DoctorSchedule.effective_until.is_(None), DoctorSchedule.effective_until >= appointment_date)
                )
            )
            sched_exists = db.execute(sched_stmt).scalar_one_or_none()
            if not sched_exists:
                raise AppointmentConflictError("The requested time is outside the doctor's scheduled working hours.")

            # 4. Check breaks
            break_stmt = (
                select(DoctorBreak)
                .where(
                    DoctorBreak.doctor_id == doctor_id,
                    DoctorBreak.is_active == True,
                    DoctorBreak.start_time < end_time,
                    DoctorBreak.end_time > start_time,
                    or_(DoctorBreak.weekday == weekday, DoctorBreak.weekday.is_(None)),
                    or_(DoctorBreak.effective_from.is_(None), DoctorBreak.effective_from <= appointment_date),
                    or_(DoctorBreak.effective_until.is_(None), DoctorBreak.effective_until >= appointment_date)
                )
            )
            break_conflict = db.execute(break_stmt).scalar_one_or_none()
            if break_conflict:
                raise AppointmentConflictError("The requested time overlaps with a scheduled break.")

            # 5. Check unavailable periods
            start_dt = datetime.combine(appointment_date, start_time)
            end_dt = datetime.combine(appointment_date, end_time)
            unavail_stmt = (
                select(DoctorUnavailablePeriod)
                .where(
                    DoctorUnavailablePeriod.doctor_id == doctor_id,
                    DoctorUnavailablePeriod.start_datetime < end_dt,
                    DoctorUnavailablePeriod.end_datetime > start_dt
                )
            )
            unavail_conflict = db.execute(unavail_stmt).scalar_one_or_none()
            if unavail_conflict:
                raise AppointmentConflictError("The doctor has declared an unavailable period during this time.")

            # 6. DOUBLE-BOOKING CHECK:
            # Row-lock active appointments for this doctor on this date and verify no overlap
            existing_overlap = db.execute(
                select(Appointment)
                .where(
                    Appointment.doctor_id == doctor_id,
                    Appointment.appointment_date == appointment_date,
                    Appointment.status.in_(["CONFIRMED", "PENDING"]),
                    Appointment.start_time < end_time,
                    Appointment.end_time > start_time
                )
                .with_for_update()
            ).scalars().first()

            if existing_overlap:
                raise AppointmentConflictError(
                    "This appointment slot has already been booked by another patient or is no longer available."
                )

            # 7. Check if patient already has a conflicting appointment
            patient_overlap = db.execute(
                select(Appointment.id).where(
                    Appointment.patient_id == patient_id,
                    Appointment.appointment_date == appointment_date,
                    Appointment.status.in_(["CONFIRMED", "PENDING"]),
                    Appointment.start_time < end_time,
                    Appointment.end_time > start_time
                )
            ).scalar_one_or_none()
            if patient_overlap:
                raise ValueError("Patient already has an active appointment scheduled during this time window.")

            # 8. Create appointment
            appointment = Appointment(
                patient_id=patient_id,
                doctor_id=doctor_id,
                appointment_date=appointment_date,
                start_time=start_time,
                end_time=end_time,
                appointment_type=appointment_type,
                status="CONFIRMED",
                reason_for_visit=reason_for_visit.strip(),
                created_by_id=created_by_user_id
            )
            db.add(appointment)
            db.flush()

            return BookingService._serialize_appointment(appointment, db=db)

    @staticmethod
    @retry_on_deadlock(max_retries=3)
    def reschedule_appointment(
        db: Session,
        appointment_id: int,
        new_date: date,
        new_start_time: time,
        new_end_time: time,
        requesting_user_id: int,
        user_roles: List[str],
        new_doctor_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Reschedules an existing appointment to a new date and time with strict concurrency locking.
        Acquires DoctorProfile row lock(s) in ascending primary-key order inside an atomic transaction
        before checking destination slot availability. Re-fetches and validates appointment state.
        """
        if new_start_time >= new_end_time:
            raise ValueError("Start time must precede end time.")

        today = date.today()
        if new_date < today:
            raise ValueError("Cannot reschedule to a past date.")

        with db.begin_nested() if db.in_transaction() else db.begin():
            # Initial probe to determine current appointment and involved doctor(s)
            probe_apt = db.execute(
                select(Appointment).where(Appointment.id == appointment_id)
            ).scalar_one_or_none()
            if not probe_apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            BookingService._validate_appointment_access(probe_apt, requesting_user_id, user_roles, db=db)

            if probe_apt.status in ["CANCELLED", "COMPLETED"]:
                raise ValueError(f"Cannot reschedule an appointment that is already {probe_apt.status}.")

            old_doc_id = probe_apt.doctor_id
            target_doc_id = new_doctor_id if (new_doctor_id is not None) else old_doc_id

            # 1. Deterministic lock acquisition order:
            # Lock DoctorProfile row(s) in ascending primary-key order first
            doc_ids_to_lock = sorted(list(set([old_doc_id, target_doc_id])))
            locked_doctors = {}
            for doc_id in doc_ids_to_lock:
                try:
                    doc = db.execute(
                        select(DoctorProfile)
                        .where(DoctorProfile.id == doc_id, DoctorProfile.is_active == True)
                        .with_for_update()
                    ).scalar_one_or_none()
                    if doc:
                        locked_doctors[doc_id] = doc
                    else:
                        raise ValueError(f"Doctor with ID {doc_id} not found or is inactive.")
                except ValueError:
                    raise
                except Exception:
                    pass

            target_doctor = locked_doctors.get(target_doc_id)

            # Reject reschedule if target doctor's assigned department is inactive
            if target_doctor and target_doctor.department and not target_doctor.department.is_active:
                raise ValueError(
                    f"Cannot reschedule appointment: Attending doctor's assigned department '{target_doctor.department.name}' is currently inactive."
                )

            # 2. Acquire row lock on Appointment record
            apt = db.execute(
                select(Appointment).where(Appointment.id == appointment_id).with_for_update()
            ).scalar_one_or_none()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            BookingService._validate_appointment_access(apt, requesting_user_id, user_roles, db=db)

            if apt.status in ["CANCELLED", "COMPLETED"]:
                raise ValueError(f"Cannot reschedule an appointment that is already {apt.status}.")

            if apt.doctor_id != old_doc_id:
                raise AppointmentConflictError("Appointment doctor was concurrently modified.")

            weekday = new_date.weekday()

            # 3. Verify target doctor holiday
            holiday_exists = db.execute(
                select(DoctorHoliday.id).where(
                    DoctorHoliday.doctor_id == target_doc_id,
                    DoctorHoliday.holiday_date == new_date
                )
            ).scalar_one_or_none()
            if holiday_exists:
                raise AppointmentConflictError("The doctor is on holiday on the selected reschedule date.")

            # 4. Verify target doctor working schedule
            sched_stmt = (
                select(DoctorSchedule)
                .where(
                    DoctorSchedule.doctor_id == target_doc_id,
                    DoctorSchedule.weekday == weekday,
                    DoctorSchedule.is_active == True,
                    DoctorSchedule.start_time <= new_start_time,
                    DoctorSchedule.end_time >= new_end_time,
                    or_(DoctorSchedule.effective_from.is_(None), DoctorSchedule.effective_from <= new_date),
                    or_(DoctorSchedule.effective_until.is_(None), DoctorSchedule.effective_until >= new_date)
                )
            )
            sched_exists = db.execute(sched_stmt).scalar_one_or_none()
            if not sched_exists:
                raise AppointmentConflictError("Selected slot falls outside the doctor's working hours.")

            # 5. Verify target doctor break conflict
            break_stmt = (
                select(DoctorBreak)
                .where(
                    DoctorBreak.doctor_id == target_doc_id,
                    DoctorBreak.is_active == True,
                    DoctorBreak.start_time < new_end_time,
                    DoctorBreak.end_time > new_start_time,
                    or_(DoctorBreak.weekday == weekday, DoctorBreak.weekday.is_(None)),
                    or_(DoctorBreak.effective_from.is_(None), DoctorBreak.effective_from <= new_date),
                    or_(DoctorBreak.effective_until.is_(None), DoctorBreak.effective_until >= new_date)
                )
            )
            break_conflict = db.execute(break_stmt).scalar_one_or_none()
            if break_conflict:
                raise AppointmentConflictError("Selected slot overlaps with a scheduled doctor break.")

            # 6. Verify target doctor unavailable periods
            start_dt = datetime.combine(new_date, new_start_time)
            end_dt = datetime.combine(new_date, new_end_time)
            unavail_stmt = (
                select(DoctorUnavailablePeriod)
                .where(
                    DoctorUnavailablePeriod.doctor_id == target_doc_id,
                    DoctorUnavailablePeriod.start_datetime < end_dt,
                    DoctorUnavailablePeriod.end_datetime > start_dt
                )
            )
            unavail_conflict = db.execute(unavail_stmt).scalar_one_or_none()
            if unavail_conflict:
                raise AppointmentConflictError("The doctor has declared an unavailable period during this time.")

            # 7. DOUBLE-BOOKING CHECK on destination slot (excluding current appointment)
            dest_overlap = db.execute(
                select(Appointment)
                .where(
                    Appointment.doctor_id == target_doc_id,
                    Appointment.appointment_date == new_date,
                    Appointment.status.in_(["CONFIRMED", "PENDING"]),
                    Appointment.start_time < new_end_time,
                    Appointment.end_time > new_start_time,
                    Appointment.id != apt.id
                )
                .with_for_update()
            ).scalars().first()

            if dest_overlap:
                raise AppointmentConflictError("The new slot is already booked by another appointment.")

            # 8. Check patient conflict (excluding current appointment)
            patient_overlap = db.execute(
                select(Appointment.id).where(
                    Appointment.patient_id == apt.patient_id,
                    Appointment.appointment_date == new_date,
                    Appointment.status.in_(["CONFIRMED", "PENDING"]),
                    Appointment.start_time < new_end_time,
                    Appointment.end_time > new_start_time,
                    Appointment.id != apt.id
                )
            ).scalar_one_or_none()
            if patient_overlap:
                raise ValueError("Patient already has an active appointment scheduled during this time window.")

            # 9. Update appointment
            if target_doc_id != apt.doctor_id:
                apt.doctor_id = target_doc_id
            apt.appointment_date = new_date
            apt.start_time = new_start_time
            apt.end_time = new_end_time
            apt.status = "CONFIRMED"
            db.flush()

            return BookingService._serialize_appointment(apt, db=db)

    @staticmethod
    @retry_on_deadlock(max_retries=3)
    def cancel_appointment(
        db: Session,
        appointment_id: int,
        reason: str,
        requesting_user_id: int,
        user_roles: List[str]
    ) -> Dict[str, Any]:
        """
        Cancels an appointment, immediately releasing the slot for others to book.
        Acquires DoctorProfile lock followed by Appointment lock to maintain uniform
        lock ordering hierarchy across all appointment lifecycle operations.
        """
        with db.begin_nested() if db.in_transaction() else db.begin():
            probe = db.execute(
                select(Appointment).where(Appointment.id == appointment_id)
            ).scalar_one_or_none()
            if not probe:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            BookingService._validate_appointment_access(probe, requesting_user_id, user_roles, db=db)

            # 1. Acquire DoctorProfile lock first
            try:
                db.execute(
                    select(DoctorProfile)
                    .where(DoctorProfile.id == probe.doctor_id, DoctorProfile.is_active == True)
                    .with_for_update()
                )
            except Exception:
                pass

            # 2. Acquire Appointment lock
            apt = db.execute(
                select(Appointment).where(Appointment.id == appointment_id).with_for_update()
            ).scalar_one_or_none()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            BookingService._validate_appointment_access(apt, requesting_user_id, user_roles, db=db)

            if apt.status == "CANCELLED":
                raise ValueError("Appointment is already cancelled.")
            if apt.status == "COMPLETED":
                raise ValueError("Completed appointments cannot be cancelled.")

            apt.status = "CANCELLED"
            apt.cancellation_reason = reason.strip() or "Cancelled by user"
            apt.cancelled_by_id = requesting_user_id
            apt.cancelled_at = datetime.now()
            db.flush()

            return BookingService._serialize_appointment(apt, db=db)

    @staticmethod
    def get_appointment(
        db: Session,
        appointment_id: int,
        requesting_user_id: int,
        user_roles: List[str]
    ) -> Optional[Dict[str, Any]]:
        """Retrieves details of an appointment with strict ownership/RBAC validation."""
        apt = db.execute(
            select(Appointment).where(Appointment.id == appointment_id)
        ).scalar_one_or_none()
        if not apt:
            return None

        BookingService._validate_appointment_access(apt, requesting_user_id, user_roles, db=db)
        is_admin_operational = (
            has_role(user_roles, [RoleEnum.ADMIN.value])
            and RoleEnum.DOCTOR.value not in user_roles
            and RoleEnum.PATIENT.value not in user_roles
        )
        return BookingService._serialize_appointment(apt, is_admin_operational=is_admin_operational, db=db)

    @staticmethod
    def list_appointments(
        db: Session,
        requesting_user_id: int,
        user_roles: List[str],
        doctor_id: Optional[int] = None,
        patient_id: Optional[int] = None,
        status: Optional[str] = None,
        target_date: Optional[date] = None,
        upcoming_only: bool = False
    ) -> List[Dict[str, Any]]:
        """Lists appointments filtered by role-based ownership and criteria."""
        stmt = select(Appointment).order_by(desc(Appointment.appointment_date), desc(Appointment.start_time))

        if has_role(user_roles, [RoleEnum.ADMIN.value, RoleEnum.RECEPTIONIST.value]):
            if doctor_id:
                stmt = stmt.where(Appointment.doctor_id == doctor_id)
            if patient_id:
                stmt = stmt.where(Appointment.patient_id == patient_id)
        elif RoleEnum.DOCTOR.value in user_roles:
            stmt = stmt.join(DoctorProfile).where(DoctorProfile.user_id == requesting_user_id)
        elif RoleEnum.PATIENT.value in user_roles:
            stmt = stmt.join(PatientProfile).where(PatientProfile.user_id == requesting_user_id)
        else:
            return []

        if status:
            stmt = stmt.where(Appointment.status == status)
        if target_date:
            stmt = stmt.where(Appointment.appointment_date == target_date)
        if upcoming_only:
            today = date.today()
            stmt = stmt.where(Appointment.appointment_date >= today, Appointment.status.in_(["CONFIRMED", "PENDING"]))

        appointments = db.execute(stmt).scalars().all()
        is_admin_operational = (
            has_role(user_roles, [RoleEnum.ADMIN.value])
            and RoleEnum.DOCTOR.value not in user_roles
            and RoleEnum.PATIENT.value not in user_roles
        )
        return [BookingService._serialize_appointment(a, is_admin_operational=is_admin_operational, db=db) for a in appointments]

    @staticmethod
    def admin_list_appointments(
        db: Session,
        search_query: Optional[str] = None,
        department_id: Optional[int] = None,
        doctor_id: Optional[int] = None,
        status: Optional[str] = None,
        appointment_type: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        date_preset: Optional[str] = None,
        page: int = 1,
        page_size: int = 25
    ) -> Dict[str, Any]:
        """
        Lists hospital-wide appointments with multi-criteria search, filtering, and pagination.
        Masks sensitive clinical details for administrators.
        """
        stmt = select(Appointment).order_by(desc(Appointment.appointment_date), desc(Appointment.start_time), desc(Appointment.id))

        if search_query and search_query.strip():
            sq = f"%{search_query.strip()}%"
            stmt = (
                stmt.outerjoin(PatientProfile, Appointment.patient_id == PatientProfile.id)
                .outerjoin(User, PatientProfile.user_id == User.id)
                .outerjoin(DoctorProfile, Appointment.doctor_id == DoctorProfile.id)
                .where(
                    or_(
                        User.username.ilike(sq),
                        User.email.ilike(sq),
                        DoctorProfile.license_number.ilike(sq)
                    )
                )
            )

        if department_id:
            stmt = stmt.join(DoctorProfile, Appointment.doctor_id == DoctorProfile.id).where(DoctorProfile.department_id == department_id)
        if doctor_id:
            stmt = stmt.where(Appointment.doctor_id == doctor_id)
        if status and status != "ALL":
            stmt = stmt.where(Appointment.status == status)
        if appointment_type and appointment_type != "ALL":
            stmt = stmt.where(Appointment.appointment_type == appointment_type)

        today = date.today()
        if date_preset == "today":
            stmt = stmt.where(Appointment.appointment_date == today)
        elif date_preset == "upcoming":
            stmt = stmt.where(Appointment.appointment_date >= today, Appointment.status.in_(["CONFIRMED", "PENDING"]))
        elif date_preset == "past":
            stmt = stmt.where(Appointment.appointment_date < today)
        else:
            if date_from:
                stmt = stmt.where(Appointment.appointment_date >= date_from)
            if date_to:
                stmt = stmt.where(Appointment.appointment_date <= date_to)

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.execute(count_stmt).scalar() or 0

        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        offset = (page - 1) * page_size

        paged_stmt = stmt.offset(offset).limit(page_size)
        items = db.execute(paged_stmt).scalars().all()

        return {
            "items": [BookingService._serialize_appointment(a, is_admin_operational=True) for a in items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    @staticmethod
    def admin_get_appointment_detail(db: Session, appointment_id: int) -> Optional[Dict[str, Any]]:
        """
        Retrieves administrative details for an appointment.
        Clinical notes and diagnoses are strictly masked.
        """
        apt = db.execute(
            select(Appointment).where(Appointment.id == appointment_id)
        ).scalar_one_or_none()
        if not apt:
            return None

        data = BookingService._serialize_appointment(apt, is_admin_operational=True)

        pat = getattr(apt, "patient", None)
        if pat:
            data["patient_gender"] = getattr(pat, "gender", "")
            data["patient_blood_group"] = getattr(pat, "blood_group", "")
            data["patient_emergency_contact"] = getattr(pat, "emergency_contact_phone", "")
        else:
            data["patient_gender"] = ""
            data["patient_blood_group"] = ""
            data["patient_emergency_contact"] = ""

        doc = getattr(apt, "doctor", None)
        if doc:
            data["doctor_license"] = getattr(doc, "license_number", "")
            data["doctor_is_active"] = getattr(doc, "is_active", True)
            specs = getattr(doc, "specialities", [])
            spec = specs[0].speciality.name if (specs and getattr(specs[0], "speciality", None)) else "General Practice"
            data["doctor_primary_speciality"] = spec
        else:
            data["doctor_license"] = ""
            data["doctor_is_active"] = True
            data["doctor_primary_speciality"] = "General Practice"

        # Fetch recent audit logs for this appointment
        logs = db.execute(
            select(ClinicalAuditLog)
            .where(ClinicalAuditLog.resource_type == "Appointment", ClinicalAuditLog.resource_id == str(appointment_id))
            .order_by(desc(ClinicalAuditLog.timestamp))
            .limit(10)
        ).scalars().all()

        data["audit_history"] = [
            {
                "id": log.id,
                "action": log.action,
                "actor_username": log.actor_username,
                "actor_role": log.actor_role,
                "timestamp": log.timestamp.isoformat() if log.timestamp else "",
                "outcome": log.outcome,
                "metadata": {},
            }
            for log in logs
        ]

        return data

    @staticmethod
    @retry_on_deadlock(max_retries=3)
    def admin_update_status(
        db: Session,
        appointment_id: int,
        new_status: str,
        reason: str = "",
        requesting_user_id: Optional[int] = None,
        user_roles: Optional[List[str]] = None,
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes permitted administrative status transitions.
        Enforces that administrators cannot transition to IN_PROGRESS or COMPLETED.
        """
        valid_statuses = ["PENDING", "CONFIRMED", "IN_PROGRESS", "COMPLETED", "CANCELLED", "NO_SHOW"]
        if new_status not in valid_statuses:
            raise ValueError(f"Invalid status '{new_status}'. Permitted: {valid_statuses}")

        if new_status in ["IN_PROGRESS", "COMPLETED"]:
            raise ValueError(
                f"Administrative transition to '{new_status}' is strictly forbidden. "
                "Only the attending doctor can initiate or complete a clinical consultation."
            )

        with db.begin_nested() if db.in_transaction() else db.begin():
            probe = db.execute(
                select(Appointment).where(Appointment.id == appointment_id)
            ).scalar_one_or_none()
            if not probe:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            # Consistent lock order: DoctorProfile first, Appointment second
            db.execute(
                select(DoctorProfile).where(DoctorProfile.id == probe.doctor_id).with_for_update()
            )
            apt = db.execute(
                select(Appointment).where(Appointment.id == appointment_id).with_for_update()
            ).scalar_one_or_none()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            if apt.status == "COMPLETED":
                raise ValueError("Completed appointments cannot be altered.")
            if apt.status == "CANCELLED":
                raise ValueError("Cancelled appointments cannot be updated directly; reschedule or create a new booking.")

            # Permitted state transitions
            if new_status == "CONFIRMED":
                if apt.status != "PENDING":
                    raise ValueError(f"Cannot confirm appointment that is currently '{apt.status}'.")
            elif new_status == "NO_SHOW":
                if apt.status != "CONFIRMED":
                    raise ValueError(f"Only CONFIRMED appointments can be marked as NO_SHOW (current: '{apt.status}').")
                today = date.today()
                if apt.appointment_date > today:
                    raise ValueError("Cannot mark an upcoming appointment as NO_SHOW before its scheduled date.")
            elif new_status == "CANCELLED":
                if not reason.strip():
                    raise ValueError("A reason is mandatory when cancelling an appointment.")
                apt.cancellation_reason = reason.strip()
                apt.cancelled_by_id = requesting_user_id
                apt.cancelled_at = datetime.now()
            elif new_status == "PENDING":
                raise ValueError("Cannot transition an active appointment back to PENDING.")

            apt.status = new_status
            db.flush()

            return BookingService._serialize_appointment(apt, is_admin_operational=True)

    @staticmethod
    def get_appointment_kpi_summary(db: Session) -> Dict[str, Any]:
        """Computes real-time operational capacity and attendance metrics across all appointments."""
        today = date.today()

        total = db.execute(select(func.count(Appointment.id))).scalar() or 0
        today_cnt = db.execute(select(func.count(Appointment.id)).where(Appointment.appointment_date == today)).scalar() or 0
        upcoming_cnt = db.execute(
            select(func.count(Appointment.id)).where(Appointment.appointment_date > today, Appointment.status.in_(["CONFIRMED", "PENDING"]))
        ).scalar() or 0
        completed_cnt = db.execute(select(func.count(Appointment.id)).where(Appointment.status == "COMPLETED")).scalar() or 0
        cancelled_cnt = db.execute(select(func.count(Appointment.id)).where(Appointment.status == "CANCELLED")).scalar() or 0
        pending_cnt = db.execute(select(func.count(Appointment.id)).where(Appointment.status == "PENDING")).scalar() or 0
        noshow_cnt = db.execute(select(func.count(Appointment.id)).where(Appointment.status == "NO_SHOW")).scalar() or 0

        cancellation_rate = round((cancelled_cnt / total * 100), 2) if total > 0 else 0.0

        # Department breakdown
        dept_stmt = (
            select(Department.name, func.count(Appointment.id))
            .select_from(Appointment)
            .join(DoctorProfile, Appointment.doctor_id == DoctorProfile.id)
            .outerjoin(Department, DoctorProfile.department_id == Department.id)
            .group_by(Department.name)
            .order_by(desc(func.count(Appointment.id)))
        )
        dept_rows = db.execute(dept_stmt).all()
        department_breakdown = [
            {"department_name": name or "Unassigned", "count": cnt}
            for name, cnt in dept_rows
        ]

        # Top 10 doctors
        doc_stmt = (
            select(User.username, Department.name, func.count(Appointment.id))
            .select_from(Appointment)
            .join(DoctorProfile, Appointment.doctor_id == DoctorProfile.id)
            .join(User, DoctorProfile.user_id == User.id)
            .outerjoin(Department, DoctorProfile.department_id == Department.id)
            .group_by(User.username, Department.name)
            .order_by(desc(func.count(Appointment.id)))
            .limit(10)
        )
        doc_rows = db.execute(doc_stmt).all()
        doctor_distribution = [
            {
                "doctor_username": u_name or "Unknown",
                "doctor_name": f"Dr. {u_name}" if u_name else "Unknown",
                "department_name": dept or "Unassigned",
                "count": cnt,
            }
            for u_name, dept, cnt in doc_rows
        ]

        return {
            "total_appointments": total,
            "today_appointments": today_cnt,
            "upcoming_appointments": upcoming_cnt,
            "completed_appointments": completed_cnt,
            "cancelled_appointments": cancelled_cnt,
            "pending_appointments": pending_cnt,
            "no_show_appointments": noshow_cnt,
            "cancellation_rate_percentage": cancellation_rate,
            "department_breakdown": department_breakdown,
            "doctor_distribution": doctor_distribution,
        }

    @staticmethod
    @retry_on_deadlock(max_retries=3)
    def update_clinical_status(
        db: Session,
        appointment_id: int,
        new_status: str,
        doctor_id: int,
        consultation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Executes permitted clinical status transitions initiated by Clinical Service.
        Authoritative validation:
        - Permitted new_status: IN_PROGRESS, COMPLETED
        - Validates assigned doctor identity
        - Rejects cancelled appointments
        - Idempotent: returns existing state if already transitioned
        """
        if new_status not in ["IN_PROGRESS", "COMPLETED"]:
            raise ValueError(f"Invalid clinical status transition '{new_status}'. Permitted: ['IN_PROGRESS', 'COMPLETED']")

        with db.begin_nested() if db.in_transaction() else db.begin():
            # Lock appointment row for update
            apt = db.execute(
                select(Appointment).where(Appointment.id == appointment_id).with_for_update()
            ).scalar_one_or_none()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            # Independent validation of assigned doctor identity
            if apt.doctor_id != doctor_id:
                raise PermissionError(
                    f"Doctor ID mismatch: Appointment {appointment_id} is assigned to doctor {apt.doctor_id}, not {doctor_id}."
                )

            if apt.status == "CANCELLED":
                raise ValueError(f"Cannot transition status of cancelled appointment {appointment_id}.")

            # Idempotency check: if already in target status, return cleanly
            if apt.status == new_status:
                return {
                    "appointment_id": apt.id,
                    "status": apt.status,
                    "doctor_id": apt.doctor_id,
                    "consultation_id": consultation_id,
                    "idempotent": True,
                }

            # State transition rules
            if new_status == "IN_PROGRESS":
                if apt.status not in ["CONFIRMED", "PENDING"]:
                    raise ValueError(f"Cannot transition appointment in status '{apt.status}' to IN_PROGRESS.")
                apt.status = "IN_PROGRESS"
            elif new_status == "COMPLETED":
                if apt.status not in ["IN_PROGRESS", "CONFIRMED"]:
                    raise ValueError(f"Cannot transition appointment in status '{apt.status}' to COMPLETED.")
                apt.status = "COMPLETED"

            db.flush()

            # Record internal audit
            audit_entry = ClinicalAuditLog(
                actor_id=None,
                actor_username="clinical-service",
                actor_role="INTERNAL_SERVICE",
                action=f"APPOINTMENT_{new_status}",
                resource_type="Appointment",
                resource_id=str(apt.id),
                patient_id=apt.patient_id,
                outcome="SUCCESS",
            )
            db.add(audit_entry)
            db.flush()

            return {
                "appointment_id": apt.id,
                "status": apt.status,
                "doctor_id": apt.doctor_id,
                "consultation_id": consultation_id,
                "idempotent": False,
            }


class PermissionDeniedError(Exception):
    """Raised when an unauthorized user attempts to access or modify an appointment."""
    pass

