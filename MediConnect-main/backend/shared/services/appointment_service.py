"""
Appointment Service
Shared business logic for appointment booking, double-booking prevention,
atomic row-locking concurrency, rescheduling, and cancellations.
"""

from datetime import datetime, date, time
from typing import Optional, Dict, Any, List
from django.db import transaction
from django.utils import timezone
from django.db.models import Q, Count
from shared.permissions.rbac import RoleEnum, has_role
from shared.services.notification_service import NotificationService


class AppointmentConflictError(Exception):
    """Raised when an appointment slot is double-booked or conflicts with an existing booking."""
    pass


class AppointmentService:
    """Centralized atomic booking engine and lifecycle operations for hospital appointments."""

    @staticmethod
    def book_appointment(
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
        from apps.core.models import (
            DoctorProfile,
            PatientProfile,
            Appointment,
            DoctorSchedule,
            DoctorBreak,
            DoctorHoliday,
            DoctorUnavailablePeriod
        )

        if start_time >= end_time:
            raise ValueError("Appointment start time must precede end time.")

        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        if appointment_date < today:
            raise ValueError("Appointments cannot be booked for past dates.")

        # Ensure valid appointment type
        valid_types = [t[0] for t in Appointment.TYPE_CHOICES]
        if appointment_type not in valid_types:
            raise ValueError(f"Invalid appointment type '{appointment_type}'. Valid: {valid_types}")

        # CRITICAL CONCURRENCY & INTEGRITY BOUNDARY:
        # Wrap entire validation and creation inside an atomic transaction with row locking.
        with transaction.atomic():
            # 1. Lock doctor profile row to serialize concurrent slot bookings for the same doctor
            doctor = (
                DoctorProfile.objects.select_for_update()
                .filter(id=doctor_id, is_active=True)
                .first()
            )
            if not doctor:
                raise ValueError(f"Doctor with ID {doctor_id} is not found or inactive.")

            # Reject new booking if the doctor's assigned department is inactive
            if doctor.department and not doctor.department.is_active:
                raise ValueError(
                    f"Cannot book appointment: Attending doctor's assigned department '{doctor.department.name}' is currently inactive."
                )

            patient = PatientProfile.objects.filter(id=patient_id).first()
            if not patient:
                raise ValueError(f"Patient with ID {patient_id} not found.")

            # 2. Check if doctor is on holiday
            if DoctorHoliday.objects.filter(doctor_id=doctor_id, holiday_date=appointment_date).exists():
                raise AppointmentConflictError("The doctor is scheduled on holiday on this date.")

            # 3. Check if doctor is available on this weekday
            weekday = appointment_date.weekday()
            sched_exists = DoctorSchedule.objects.filter(
                doctor_id=doctor_id,
                weekday=weekday,
                is_active=True,
                start_time__lte=start_time,
                end_time__gte=end_time
            ).filter(
                Q(effective_from__isnull=True) | Q(effective_from__lte=appointment_date),
                Q(effective_until__isnull=True) | Q(effective_until__gte=appointment_date)
            ).exists()
            if not sched_exists:
                raise AppointmentConflictError("The requested time is outside the doctor's scheduled working hours.")

            # 4. Check breaks
            break_conflict = DoctorBreak.objects.filter(
                doctor_id=doctor_id,
                is_active=True,
                start_time__lt=end_time,
                end_time__gt=start_time
            ).filter(
                Q(weekday=weekday) | Q(weekday__isnull=True)
            ).filter(
                Q(effective_from__isnull=True) | Q(effective_from__lte=appointment_date),
                Q(effective_until__isnull=True) | Q(effective_until__gte=appointment_date)
            ).exists()
            if break_conflict:
                raise AppointmentConflictError("The requested time overlaps with a scheduled break.")

            # 5. Check unavailable periods
            start_dt = timezone.make_aware(datetime.combine(appointment_date, start_time))
            end_dt = timezone.make_aware(datetime.combine(appointment_date, end_time))
            unavail_conflict = DoctorUnavailablePeriod.objects.filter(
                doctor_id=doctor_id,
                start_datetime__lt=end_dt,
                end_datetime__gt=start_dt
            ).exists()
            if unavail_conflict:
                raise AppointmentConflictError("The doctor has declared an unavailable period during this time.")

            # 6. DOUBLE-BOOKING CHECK:
            # Row-lock active appointments for this doctor on this date and verify no overlap
            existing_overlap = (
                Appointment.objects.select_for_update()
                .filter(
                    doctor_id=doctor_id,
                    appointment_date=appointment_date,
                    status__in=["CONFIRMED", "PENDING"],
                    start_time__lt=end_time,
                    end_time__gt=start_time
                )
                .exists()
            )
            if existing_overlap:
                raise AppointmentConflictError(
                    "This appointment slot has already been booked by another patient or is no longer available."
                )

            # 7. Check if patient already has a conflicting appointment
            patient_overlap = Appointment.objects.filter(
                patient_id=patient_id,
                appointment_date=appointment_date,
                status__in=["CONFIRMED", "PENDING"],
                start_time__lt=end_time,
                end_time__gt=start_time
            ).exists()
            if patient_overlap:
                raise ValueError("Patient already has an active appointment scheduled during this time window.")

            # 8. Create appointment
            appointment = Appointment.objects.create(
                patient=patient,
                doctor=doctor,
                appointment_date=appointment_date,
                start_time=start_time,
                end_time=end_time,
                appointment_type=appointment_type,
                status="CONFIRMED",
                reason_for_visit=reason_for_visit.strip(),
                created_by_id=created_by_user_id
            )

            # Post-commit notification hook
            apt_id = appointment.id
            transaction.on_commit(lambda a=apt_id: NotificationService.notify_appointment_booked(a))

            return AppointmentService._serialize_appointment(appointment)

    @staticmethod
    def reschedule_appointment(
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
        Acquires DoctorProfile row lock(s) in ascending primary-key order inside transaction.atomic()
        before checking destination slot availability. Re-fetches and validates appointment state.
        """
        from apps.core.models import (
            Appointment,
            DoctorProfile,
            DoctorSchedule,
            DoctorBreak,
            DoctorHoliday,
            DoctorUnavailablePeriod
        )

        if new_start_time >= new_end_time:
            raise ValueError("Start time must precede end time.")

        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        if new_date < today:
            raise ValueError("Cannot reschedule to a past date.")

        with transaction.atomic():
            # Initial probe to determine current appointment and involved doctor(s)
            probe_apt = Appointment.objects.filter(id=appointment_id).first()
            if not probe_apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            AppointmentService._validate_appointment_access(probe_apt, requesting_user_id, user_roles)

            if probe_apt.status in ["CANCELLED", "COMPLETED"]:
                raise ValueError(f"Cannot reschedule an appointment that is already {probe_apt.status}.")

            old_doc_id = probe_apt.doctor_id
            target_doc_id = new_doctor_id if (new_doctor_id is not None) else old_doc_id

            # 1. Deterministic lock acquisition order:
            # Lock DoctorProfile row(s) in ascending primary-key order first (Level 1 in hierarchy)
            doc_ids_to_lock = sorted(list(set([old_doc_id, target_doc_id])))
            locked_doctors = {}
            for doc_id in doc_ids_to_lock:
                doc = (
                    DoctorProfile.objects.select_for_update()
                    .filter(id=doc_id, is_active=True)
                    .first()
                )
                if not doc:
                    raise ValueError(f"Doctor with ID {doc_id} not found or is inactive.")
                locked_doctors[doc_id] = doc

            target_doctor = locked_doctors[target_doc_id]

            # Reject reschedule if the target doctor's assigned department is inactive (Phase 5B invariant)
            if target_doctor.department and not target_doctor.department.is_active:
                raise ValueError(
                    f"Cannot reschedule appointment: Attending doctor's assigned department '{target_doctor.department.name}' is currently inactive."
                )

            # 2. Acquire row lock on the Appointment record (Level 2 in hierarchy)
            apt = Appointment.objects.select_for_update().filter(id=appointment_id).first()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            # Re-fetch and re-validate appointment state after locks are acquired
            AppointmentService._validate_appointment_access(apt, requesting_user_id, user_roles)

            if apt.status in ["CANCELLED", "COMPLETED"]:
                raise ValueError(f"Cannot reschedule an appointment that is already {apt.status}.")

            if apt.doctor_id != old_doc_id:
                raise AppointmentConflictError("Appointment doctor was concurrently modified.")

            weekday = new_date.weekday()

            # 3. Verify target doctor holiday
            if DoctorHoliday.objects.filter(doctor_id=target_doc_id, holiday_date=new_date).exists():
                raise AppointmentConflictError("The doctor is on holiday on the selected reschedule date.")

            # 4. Verify target doctor working schedule
            sched_exists = DoctorSchedule.objects.filter(
                doctor_id=target_doc_id,
                weekday=weekday,
                is_active=True,
                start_time__lte=new_start_time,
                end_time__gte=new_end_time
            ).exists()
            if not sched_exists:
                raise AppointmentConflictError("Selected slot falls outside the doctor's working hours.")

            # 5. Verify target doctor break conflict
            break_conflict = DoctorBreak.objects.filter(
                doctor_id=target_doc_id,
                is_active=True,
                start_time__lt=new_end_time,
                end_time__gt=new_start_time
            ).filter(Q(weekday=weekday) | Q(weekday__isnull=True)).exists()
            if break_conflict:
                raise AppointmentConflictError("Selected slot overlaps with a scheduled doctor break.")

            # 6. Verify target doctor unavailable periods
            start_dt = timezone.make_aware(datetime.combine(new_date, new_start_time))
            end_dt = timezone.make_aware(datetime.combine(new_date, new_end_time))
            unavail_conflict = DoctorUnavailablePeriod.objects.filter(
                doctor_id=target_doc_id,
                start_datetime__lt=end_dt,
                end_datetime__gt=start_dt
            ).exists()
            if unavail_conflict:
                raise AppointmentConflictError("The doctor has declared an unavailable period during this time.")

            # 7. DOUBLE-BOOKING CHECK on destination slot:
            # Revalidate the destination slot availability, excluding the appointment being rescheduled
            overlap = (
                Appointment.objects.select_for_update()
                .filter(
                    doctor_id=target_doc_id,
                    appointment_date=new_date,
                    status__in=["CONFIRMED", "PENDING"],
                    start_time__lt=new_end_time,
                    end_time__gt=new_start_time
                )
                .exclude(id=apt.id)
                .exists()
            )
            if overlap:
                raise AppointmentConflictError("The new slot is already booked by another appointment.")

            # 8. Check patient conflict:
            patient_overlap = (
                Appointment.objects.filter(
                    patient_id=apt.patient_id,
                    appointment_date=new_date,
                    status__in=["CONFIRMED", "PENDING"],
                    start_time__lt=new_end_time,
                    end_time__gt=new_start_time
                )
                .exclude(id=apt.id)
                .exists()
            )
            if patient_overlap:
                raise ValueError("Patient already has an active appointment scheduled during this time window.")

            # 9. Update appointment
            if target_doc_id != apt.doctor_id:
                apt.doctor = target_doctor
            apt.appointment_date = new_date
            apt.start_time = new_start_time
            apt.end_time = new_end_time
            apt.status = "CONFIRMED"
            apt.save()

            # Record clinical audit log for rescheduling inside the transaction
            audit_id = None
            try:
                from shared.services.clinical_audit_service import ClinicalAuditService
                from apps.accounts.models import User
                actor = User.objects.filter(id=requesting_user_id).first() if requesting_user_id else None
                username = actor.username if actor else "system"
                primary_role = user_roles[0] if user_roles else "USER"
                audit_entry = ClinicalAuditService.log_clinical_event(
                    action="APPOINTMENT_RESCHEDULE",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    patient_id=apt.patient_id,
                    actor_id=requesting_user_id,
                    actor_username=username,
                    actor_role=primary_role,
                    metadata={
                        "new_date": str(new_date),
                        "new_start_time": str(new_start_time),
                        "new_end_time": str(new_end_time),
                        "doctor_id": target_doc_id
                    }
                )
                if audit_entry and hasattr(audit_entry, "id") and audit_entry.id:
                    audit_id = audit_entry.id
            except Exception:
                audit_id = None

            # Reschedule event idempotency key:
            # Uses the unique clinical audit log ID created in this transaction.
            # If no valid audit ID exists, safely pass None to avoid suppressing future reschedules.
            dedup_key = f"APPOINTMENT_RESCHEDULE:{apt.id}:audit:{audit_id}" if audit_id else None

            # Post-commit notification hook
            apt_id = apt.id
            date_str = str(new_date)
            time_str = new_start_time.strftime("%H:%M")
            transaction.on_commit(
                lambda a=apt_id, d=date_str, t=time_str, k=dedup_key: NotificationService.notify_appointment_rescheduled(
                    appointment_id=a,
                    new_date=d,
                    new_time=t,
                    deduplication_key=k
                )
            )

            return AppointmentService._serialize_appointment(apt)

    @staticmethod
    def cancel_appointment(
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
        from apps.core.models import Appointment, DoctorProfile

        with transaction.atomic():
            probe = Appointment.objects.filter(id=appointment_id).first()
            if not probe:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            # Validate initial access
            AppointmentService._validate_appointment_access(probe, requesting_user_id, user_roles)

            # 1. Acquire DoctorProfile lock first to maintain strict lock hierarchy (DoctorProfile -> Appointment)
            doctor = (
                DoctorProfile.objects.select_for_update()
                .filter(id=probe.doctor_id, is_active=True)
                .first()
            )

            # 2. Acquire Appointment lock
            apt = Appointment.objects.select_for_update().filter(id=appointment_id).first()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            # Re-fetch and re-validate appointment state after locks are acquired
            AppointmentService._validate_appointment_access(apt, requesting_user_id, user_roles)

            if apt.status == "CANCELLED":
                raise ValueError("Appointment is already cancelled.")
            if apt.status == "COMPLETED":
                raise ValueError("Completed appointments cannot be cancelled.")

            apt.status = "CANCELLED"
            apt.cancellation_reason = reason.strip() or "Cancelled by user"
            apt.cancelled_by_id = requesting_user_id
            apt.cancelled_at = timezone.now()
            apt.save()

            # Post-commit notification hook
            apt_id = apt.id
            cancel_reason = apt.cancellation_reason
            transaction.on_commit(lambda a=apt_id, r=cancel_reason: NotificationService.notify_appointment_cancelled(a, r))

            # Record clinical audit log for cancellation
            try:
                from shared.services.clinical_audit_service import ClinicalAuditService
                from apps.accounts.models import User
                actor = User.objects.filter(id=requesting_user_id).first() if requesting_user_id else None
                username = actor.username if actor else "system"
                primary_role = user_roles[0] if user_roles else "USER"
                ClinicalAuditService.log_clinical_event(
                    action="APPOINTMENT_CANCEL",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    patient_id=apt.patient_id,
                    actor_id=requesting_user_id,
                    actor_username=username,
                    actor_role=primary_role,
                    metadata={"reason": apt.cancellation_reason}
                )
            except Exception:
                pass

            return AppointmentService._serialize_appointment(apt)

    @staticmethod
    def get_appointment(appointment_id: int, requesting_user_id: int, user_roles: List[str]) -> Optional[Dict[str, Any]]:
        """Retrieves details of an appointment with strict ownership/RBAC validation."""
        from apps.core.models import Appointment
        apt = (
            Appointment.objects.filter(id=appointment_id)
            .select_related("patient__user", "doctor__user", "doctor__department")
            .first()
        )
        if not apt:
            return None

        AppointmentService._validate_appointment_access(apt, requesting_user_id, user_roles)
        return AppointmentService._serialize_appointment(apt)

    @staticmethod
    def list_appointments(
        requesting_user_id: int,
        user_roles: List[str],
        doctor_id: Optional[int] = None,
        patient_id: Optional[int] = None,
        status: Optional[str] = None,
        target_date: Optional[date] = None,
        upcoming_only: bool = False
    ) -> List[Dict[str, Any]]:
        """Lists appointments filtered by role-based ownership and criteria."""
        from apps.core.models import Appointment

        qs = (
            Appointment.objects.select_related("patient__user", "doctor__user", "doctor__department", "consultation")
            .order_by("-appointment_date", "-start_time")
        )

        # RBAC Filtering:
        # If user is strictly PATIENT (without Admin/Receptionist), scope to patient only
        if RoleEnum.ADMIN.value in user_roles or RoleEnum.RECEPTIONIST.value in user_roles:
            if doctor_id:
                qs = qs.filter(doctor_id=doctor_id)
            if patient_id:
                qs = qs.filter(patient_id=patient_id)
        elif RoleEnum.DOCTOR.value in user_roles:
            qs = qs.filter(doctor__user_id=requesting_user_id)
        elif RoleEnum.PATIENT.value in user_roles:
            qs = qs.filter(patient__user_id=requesting_user_id)
        else:
            return []

        if status:
            qs = qs.filter(status=status)
        if target_date:
            qs = qs.filter(appointment_date=target_date)
        if upcoming_only:
            today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
            qs = qs.filter(appointment_date__gte=today, status__in=["CONFIRMED", "PENDING"])

        is_admin_operational = (
            RoleEnum.ADMIN.value in user_roles
            and RoleEnum.DOCTOR.value not in user_roles
            and RoleEnum.PATIENT.value not in user_roles
        )

        return [AppointmentService._serialize_appointment(a, is_admin_operational=is_admin_operational) for a in qs]

    @staticmethod
    def _validate_appointment_access(apt, requesting_user_id: int, user_roles: List[str]) -> None:
        """Enforces that the user is the owning patient, assigned doctor, receptionist, or admin."""
        if RoleEnum.ADMIN.value in user_roles or RoleEnum.RECEPTIONIST.value in user_roles:
            return

        is_patient = apt.patient.user_id == requesting_user_id
        is_doctor = apt.doctor.user_id == requesting_user_id

        if not (is_patient or is_doctor):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied("Access Denied: You do not have permission to view or modify this appointment.")

    @staticmethod
    def _serialize_appointment(a, is_admin_operational: bool = False) -> Dict[str, Any]:
        dept_name = a.doctor.department.name if (a.doctor and a.doctor.department) else "General"
        consultation_id = None
        consultation_status = None
        if not is_admin_operational:
            try:
                if hasattr(a, "consultation") and a.consultation:
                    consultation_id = a.consultation.id
                    consultation_status = a.consultation.status
            except Exception:
                pass

        cancelled_by_user = a.cancelled_by.username if getattr(a, "cancelled_by", None) else None
        created_by_user = a.created_by.username if getattr(a, "created_by", None) else None

        return {
            "id": a.id,
            "patient_id": a.patient_id,
            "patient_name": a.patient.user.username if a.patient and a.patient.user else "Unknown",
            "patient_email": a.patient.user.email if a.patient and a.patient.user else "",
            "doctor_id": a.doctor_id,
            "doctor_name": f"Dr. {a.doctor.user.username}" if a.doctor and a.doctor.user else "Unknown",
            "doctor_username": a.doctor.user.username if a.doctor and a.doctor.user else "Unknown",
            "doctor_license": a.doctor.license_number if a.doctor else "",
            "department_id": a.doctor.department_id if a.doctor else None,
            "department_name": dept_name,
            "appointment_date": a.appointment_date.isoformat(),
            "start_time": a.start_time.strftime("%H:%M"),
            "end_time": a.end_time.strftime("%H:%M"),
            "appointment_type": a.appointment_type,
            "status": a.status,
            "consultation_id": consultation_id,
            "consultation_status": consultation_status,
            "reason_for_visit": None if is_admin_operational else a.reason_for_visit,
            "cancellation_reason": a.cancellation_reason or "",
            "cancelled_by": cancelled_by_user,
            "cancelled_at": a.cancelled_at.isoformat() if a.cancelled_at else None,
            "created_by": created_by_user,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }

    # -------------------------------------------------------------------------
    # Phase 5E: Administrative Appointment Oversight & Operational Methods
    # -------------------------------------------------------------------------
    @staticmethod
    def admin_list_appointments(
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
        Optimized with select_related to prevent N+1 database queries.
        """
        from apps.core.models import Appointment

        qs = (
            Appointment.objects.select_related(
                "patient__user",
                "doctor__user",
                "doctor__department",
                "cancelled_by",
                "created_by"
            )
            .order_by("-appointment_date", "-start_time", "-id")
        )

        if search_query and search_query.strip():
            sq = search_query.strip()
            qs = qs.filter(
                Q(patient__user__username__icontains=sq)
                | Q(patient__user__email__icontains=sq)
                | Q(doctor__user__username__icontains=sq)
                | Q(doctor__license_number__icontains=sq)
            )

        if department_id:
            qs = qs.filter(doctor__department_id=department_id)
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if status and status != "ALL":
            qs = qs.filter(status=status)
        if appointment_type and appointment_type != "ALL":
            qs = qs.filter(appointment_type=appointment_type)

        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        if date_preset == "today":
            qs = qs.filter(appointment_date=today)
        elif date_preset == "upcoming":
            qs = qs.filter(appointment_date__gte=today, status__in=["CONFIRMED", "PENDING"])
        elif date_preset == "past":
            qs = qs.filter(appointment_date__lt=today)
        else:
            if date_from:
                qs = qs.filter(appointment_date__gte=date_from)
            if date_to:
                qs = qs.filter(appointment_date__lte=date_to)

        total = qs.count()
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        offset = (page - 1) * page_size

        items = [
            AppointmentService._serialize_appointment(a, is_admin_operational=True)
            for a in qs[offset : offset + page_size]
        ]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    @staticmethod
    def admin_get_appointment_detail(appointment_id: int) -> Optional[Dict[str, Any]]:
        """
        Retrieves comprehensive administrative details for a single appointment.
        Enforces strict clinical information masking (no diagnosis, notes, or prescriptions).
        """
        from apps.core.models import Appointment, ClinicalAuditLog

        apt = (
            Appointment.objects.filter(id=appointment_id)
            .select_related(
                "patient__user",
                "doctor__user",
                "doctor__department",
                "cancelled_by",
                "created_by"
            )
            .first()
        )
        if not apt:
            return None

        data = AppointmentService._serialize_appointment(apt, is_admin_operational=True)

        if apt.patient:
            data["patient_gender"] = apt.patient.gender
            data["patient_blood_group"] = apt.patient.blood_group
            data["patient_emergency_contact"] = apt.patient.emergency_contact_phone
        else:
            data["patient_gender"] = ""
            data["patient_blood_group"] = ""
            data["patient_emergency_contact"] = ""

        if apt.doctor:
            data["doctor_license"] = apt.doctor.license_number
            data["doctor_is_active"] = apt.doctor.is_active
            spec = apt.doctor.specialities.first() if hasattr(apt.doctor, "specialities") else None
            data["doctor_primary_speciality"] = spec.name if spec else "General Practice"
        else:
            data["doctor_license"] = ""
            data["doctor_is_active"] = False
            data["doctor_primary_speciality"] = ""

        # Fetch recent audit logs for this appointment
        logs = (
            ClinicalAuditLog.objects.filter(resource_type="Appointment", resource_id=str(appointment_id))
            .order_by("-timestamp")[:10]
        )
        data["audit_history"] = [
            {
                "id": log.id,
                "action": log.action,
                "actor_username": log.actor_username,
                "actor_role": log.actor_role,
                "timestamp": log.timestamp.isoformat(),
                "outcome": log.outcome,
                "metadata": log.metadata,
            }
            for log in logs
        ]

        return data

    @staticmethod
    def admin_update_status(
        appointment_id: int,
        new_status: str,
        reason: str = "",
        requesting_user_id: Optional[int] = None,
        user_roles: Optional[List[str]] = None,
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes permitted administrative status transitions on an appointment.
        Enforces that administrators cannot transition to IN_PROGRESS or COMPLETED.
        """
        from apps.core.models import Appointment, DoctorProfile
        from apps.accounts.models import User

        valid_statuses = [s[0] for s in Appointment.STATUS_CHOICES]
        if new_status not in valid_statuses:
            raise ValueError(f"Invalid status '{new_status}'. Permitted: {valid_statuses}")

        if new_status in ["IN_PROGRESS", "COMPLETED"]:
            raise ValueError(
                f"Administrative transition to '{new_status}' is strictly forbidden. "
                "Only the attending doctor can initiate or complete a clinical consultation."
            )

        with transaction.atomic():
            probe = Appointment.objects.filter(id=appointment_id).first()
            if not probe:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            # Consistent locking order: DoctorProfile first, Appointment second
            DoctorProfile.objects.select_for_update().filter(id=probe.doctor_id).first()
            apt = Appointment.objects.select_for_update().filter(id=appointment_id).first()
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
                today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
                if apt.appointment_date > today:
                    raise ValueError("Cannot mark an upcoming appointment as NO_SHOW before its scheduled date.")
            elif new_status == "CANCELLED":
                if not reason.strip():
                    raise ValueError("A reason is mandatory when cancelling an appointment.")
                apt.cancellation_reason = reason.strip()
                apt.cancelled_by_id = requesting_user_id
                apt.cancelled_at = timezone.now()
            elif new_status == "PENDING":
                raise ValueError("Cannot transition an active appointment back to PENDING.")

            old_status = apt.status
            apt.status = new_status
            apt.save()

            # Post-commit notification hook
            apt_id = apt.id
            if new_status == "CONFIRMED":
                transaction.on_commit(lambda a=apt_id: NotificationService.notify_appointment_confirmed(a))
            elif new_status == "CANCELLED":
                cancel_reason = reason.strip()
                transaction.on_commit(lambda a=apt_id, r=cancel_reason: NotificationService.notify_appointment_cancelled(a, r))

            # Audit event
            try:
                from shared.services.clinical_audit_service import ClinicalAuditService
                user = User.objects.filter(id=requesting_user_id).first() if requesting_user_id else None
                username = user.username if user else "system"
                primary_role = "ADMIN"
                ClinicalAuditService.log_clinical_event(
                    action=f"APPOINTMENT_{new_status}",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    patient_id=apt.patient_id,
                    actor_id=requesting_user_id,
                    actor_username=username,
                    actor_role=primary_role,
                    ip_address=ip_address,
                    metadata={"old_status": old_status, "new_status": new_status, "reason": reason}
                )
            except Exception:
                pass

            return AppointmentService._serialize_appointment(apt, is_admin_operational=True)

    @staticmethod
    def get_appointment_kpi_summary() -> Dict[str, Any]:
        """
        Computes real-time operational capacity and attendance metrics across all hospital appointments.
        Derived strictly from live database records using aggregate queries.
        """
        from apps.core.models import Appointment

        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()

        stats = Appointment.objects.aggregate(
            total_appointments=Count("id"),
            today_appointments=Count("id", filter=Q(appointment_date=today)),
            upcoming_appointments=Count("id", filter=Q(appointment_date__gt=today, status__in=["CONFIRMED", "PENDING"])),
            completed_appointments=Count("id", filter=Q(status="COMPLETED")),
            cancelled_appointments=Count("id", filter=Q(status="CANCELLED")),
            pending_appointments=Count("id", filter=Q(status="PENDING")),
            no_show_appointments=Count("id", filter=Q(status="NO_SHOW")),
        )

        total = stats["total_appointments"] or 0
        cancelled = stats["cancelled_appointments"] or 0
        cancellation_rate = round((cancelled / total * 100), 2) if total > 0 else 0.0

        # Department breakdown
        dept_qs = (
            Appointment.objects.values("doctor__department__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        department_breakdown = [
            {
                "department_name": item["doctor__department__name"] or "Unassigned",
                "count": item["count"],
            }
            for item in dept_qs
        ]

        # Top 10 doctors by appointment volume
        doc_qs = (
            Appointment.objects.values("doctor__user__username", "doctor__department__name")
            .annotate(count=Count("id"))
            .order_by("-count")[:10]
        )
        doctor_distribution = [
            {
                "doctor_username": item["doctor__user__username"] or "Unknown",
                "doctor_name": f"Dr. {item['doctor__user__username']}" if item["doctor__user__username"] else "Unknown",
                "department_name": item["doctor__department__name"] or "Unassigned",
                "count": item["count"],
            }
            for item in doc_qs
        ]

        return {
            "total_appointments": total,
            "today_appointments": stats["today_appointments"] or 0,
            "upcoming_appointments": stats["upcoming_appointments"] or 0,
            "completed_appointments": stats["completed_appointments"] or 0,
            "cancelled_appointments": cancelled,
            "pending_appointments": stats["pending_appointments"] or 0,
            "no_show_appointments": stats["no_show_appointments"] or 0,
            "cancellation_rate_percentage": cancellation_rate,
            "department_breakdown": department_breakdown,
            "doctor_distribution": doctor_distribution,
        }
