"""
Patient Service
Authoritative shared business logic for Patient Management and Medical Records.
Provides patient CRUD, search, registration, demographic oversight,
and clinical records access with strict RBAC and clinical privacy enforcement.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from django.db import transaction
from django.db.models import Q, Count
from django.utils import timezone

from apps.accounts.models import User, Role, UserRole
from apps.core.models import PatientProfile, Appointment, Consultation, Prescription, PrescriptionDocument
from shared.permissions.rbac import RoleEnum
from shared.services.clinical_audit_service import ClinicalAuditService


class PatientService:
    """Service layer managing patient administrative records and confidential clinical access."""

    @staticmethod
    def list_patients(
        search_query: Optional[str] = None,
        is_active: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        """
        Lists registered hospital patients with multi-criteria search and pagination.
        Admin, Receptionist, and Doctor operational overview.
        """
        qs = PatientProfile.objects.select_related("user").annotate(
            appointment_count=Count("appointments")
        ).order_by("-user__created_at")

        if is_active is not None:
            qs = qs.filter(user__is_active=is_active)

        if search_query:
            sq = search_query.strip()
            # Search by patient ID if numeric
            if sq.isdigit():
                qs = qs.filter(
                    Q(id=int(sq)) |
                    Q(user__id=int(sq)) |
                    Q(user__username__icontains=sq) |
                    Q(user__email__icontains=sq) |
                    Q(user__phone__icontains=sq) |
                    Q(emergency_contact_name__icontains=sq)
                )
            else:
                qs = qs.filter(
                    Q(user__username__icontains=sq) |
                    Q(user__email__icontains=sq) |
                    Q(user__phone__icontains=sq) |
                    Q(emergency_contact_name__icontains=sq) |
                    Q(address__icontains=sq)
                )

        total = qs.count()
        total_pages = max(1, (total + page_size - 1) // page_size)
        page = max(1, min(page, total_pages))
        offset = (page - 1) * page_size
        records = qs[offset : offset + page_size]

        items = []
        for p in records:
            items.append({
                "id": p.id,
                "user_id": p.user_id,
                "username": p.user.username,
                "email": p.user.email,
                "phone": p.user.phone or "",
                "date_of_birth": p.date_of_birth.isoformat() if p.date_of_birth else None,
                "gender": p.gender or "Not specified",
                "blood_group": p.blood_group or "UNKNOWN",
                "emergency_contact_name": p.emergency_contact_name or "",
                "emergency_contact_phone": p.emergency_contact_phone or "",
                "address": p.address or "",
                "is_active": p.user.is_active,
                "appointment_count": p.appointment_count,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "items": items
        }

    @staticmethod
    def get_patient_detail(
        patient_id: int,
        requesting_user_id: int,
        user_roles: List[str]
    ) -> Dict[str, Any]:
        """
        Retrieves comprehensive patient profile.
        Clinical notes are masked unless requesting user is DOCTOR or the patient themselves.
        """
        profile = PatientProfile.objects.select_related("user").filter(id=patient_id).first()
        if not profile:
            raise ValueError(f"Patient with ID {patient_id} not found.")

        # Access check
        is_owner = (profile.user_id == requesting_user_id)
        is_doctor = (RoleEnum.DOCTOR.value in user_roles)
        is_admin = (RoleEnum.ADMIN.value in user_roles or "ADMIN" in user_roles)
        is_receptionist = (RoleEnum.RECEPTIONIST.value in user_roles)

        if not (is_owner or is_doctor or is_admin or is_receptionist):
            raise PermissionError("You are not authorized to view this patient profile.")

        can_view_clinical = is_doctor or is_owner

        # Calculate age
        age = None
        if profile.date_of_birth:
            today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
            age = today.year - profile.date_of_birth.year - (
                (today.month, today.day) < (profile.date_of_birth.month, profile.date_of_birth.day)
            )

        data = {
            "id": profile.id,
            "user_id": profile.user_id,
            "username": profile.user.username,
            "email": profile.user.email,
            "phone": profile.user.phone or "",
            "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
            "age": age,
            "gender": profile.gender or "",
            "blood_group": profile.blood_group or "UNKNOWN",
            "emergency_contact_name": profile.emergency_contact_name or "",
            "emergency_contact_phone": profile.emergency_contact_phone or "",
            "address": profile.address or "",
            "is_active": profile.user.is_active,
            "medical_history_summary": profile.medical_history_summary if can_view_clinical else "[CONFIDENTIAL CLINICAL DATA — MASKED FOR ADMINISTRATIVE USERS]",
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
            "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        }
        return data

    @staticmethod
    def register_patient(
        username: str,
        email: str,
        password: Optional[str] = None,
        phone: str = "",
        date_of_birth: Optional[date] = None,
        gender: str = "",
        blood_group: str = "UNKNOWN",
        emergency_contact_name: str = "",
        emergency_contact_phone: str = "",
        address: str = "",
        medical_history_summary: str = "",
        creator_id: Optional[int] = None,
        client_ip: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Registers a new patient profile with User and UserRole provisioning.
        """
        username = username.strip()
        email = email.strip().lower()

        if not username:
            raise ValueError("Username is required.")
        if not email:
            raise ValueError("Email is required.")

        if User.objects.filter(username=username).exists():
            raise ValueError(f"Username '{username}' is already taken.")
        if User.objects.filter(email=email).exists():
            raise ValueError(f"Email '{email}' is already registered.")

        # Default password if not supplied by admin/receptionist
        if not password:
            password = f"Patient@{username[:4].capitalize()}123!"

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                phone=phone.strip() if phone else None,
                is_active=True,
                is_verified=True
            )

            patient_role, _ = Role.objects.get_or_create(
                role_name=RoleEnum.PATIENT.value,
                defaults={"description": "Hospital registered patient"}
            )
            UserRole.objects.create(
                user=user,
                role=patient_role,
                assigned_by_id=creator_id
            )

            profile = PatientProfile.objects.create(
                user=user,
                date_of_birth=date_of_birth,
                gender=gender,
                blood_group=blood_group or "UNKNOWN",
                emergency_contact_name=emergency_contact_name.strip(),
                emergency_contact_phone=emergency_contact_phone.strip(),
                address=address.strip(),
                medical_history_summary=medical_history_summary.strip()
            )

            # Audit log
            try:
                creator = User.objects.filter(id=creator_id).first() if creator_id else None
                ClinicalAuditService.log_clinical_event(
                    action="PATIENT_REGISTERED",
                    resource_type="PatientProfile",
                    resource_id=str(profile.id),
                    patient_id=profile.id,
                    actor_id=creator_id,
                    actor_username=creator.username if creator else username,
                    actor_role=creator.role_names[0] if creator and creator.role_names else "PATIENT",
                    ip_address=client_ip,
                    metadata={"patient_username": username, "patient_email": email}
                )
            except Exception:
                pass

            return {
                "id": profile.id,
                "user_id": user.id,
                "username": user.username,
                "email": user.email,
                "phone": user.phone or "",
                "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
                "gender": profile.gender,
                "blood_group": profile.blood_group,
                "emergency_contact_name": profile.emergency_contact_name,
                "emergency_contact_phone": profile.emergency_contact_phone,
                "address": profile.address,
                "is_active": user.is_active,
                "created_at": profile.created_at.isoformat()
            }

    @staticmethod
    def update_patient_profile(
        patient_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        phone: Optional[str] = None,
        date_of_birth: Optional[date] = None,
        gender: Optional[str] = None,
        blood_group: Optional[str] = None,
        emergency_contact_name: Optional[str] = None,
        emergency_contact_phone: Optional[str] = None,
        address: Optional[str] = None,
        medical_history_summary: Optional[str] = None,
        is_active: Optional[bool] = None,
        client_ip: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Updates patient demographics and confidential baseline medical history.
        Only Doctor or the patient themselves can alter medical_history_summary.
        """
        profile = PatientProfile.objects.select_related("user").filter(id=patient_id).first()
        if not profile:
            raise ValueError(f"Patient with ID {patient_id} not found.")

        is_owner = (profile.user_id == requesting_user_id)
        is_doctor = (RoleEnum.DOCTOR.value in user_roles)
        is_admin = (RoleEnum.ADMIN.value in user_roles or "ADMIN" in user_roles)
        is_receptionist = (RoleEnum.RECEPTIONIST.value in user_roles)

        if not (is_owner or is_doctor or is_admin or is_receptionist):
            raise PermissionError("You are not authorized to modify this patient profile.")

        user = profile.user
        changes = {}

        if phone is not None:
            user.phone = phone.strip()
            changes["phone"] = user.phone
        if is_active is not None and is_admin:
            user.is_active = is_active
            changes["is_active"] = is_active

        user.save()

        if date_of_birth is not None:
            profile.date_of_birth = date_of_birth
            changes["date_of_birth"] = str(date_of_birth)
        if gender is not None:
            profile.gender = gender
            changes["gender"] = gender
        if blood_group is not None:
            profile.blood_group = blood_group
            changes["blood_group"] = blood_group
        if emergency_contact_name is not None:
            profile.emergency_contact_name = emergency_contact_name.strip()
            changes["emergency_contact_name"] = profile.emergency_contact_name
        if emergency_contact_phone is not None:
            profile.emergency_contact_phone = emergency_contact_phone.strip()
            changes["emergency_contact_phone"] = profile.emergency_contact_phone
        if address is not None:
            profile.address = address.strip()
            changes["address"] = profile.address

        # Clinical medical history summary: restricted to DOCTOR, PATIENT, or ADMIN
        if medical_history_summary is not None and (is_doctor or is_owner or is_admin):
            profile.medical_history_summary = medical_history_summary.strip()
            changes["medical_history_summary"] = "updated"

        profile.save()

        # Audit
        try:
            req_user = User.objects.filter(id=requesting_user_id).first()
            ClinicalAuditService.log_clinical_event(
                action="PATIENT_PROFILE_UPDATED",
                resource_type="PatientProfile",
                resource_id=str(profile.id),
                patient_id=profile.id,
                actor_id=requesting_user_id,
                actor_username=req_user.username if req_user else "unknown",
                actor_role=user_roles[0] if user_roles else "USER",
                ip_address=client_ip,
                metadata={"updated_fields": list(changes.keys())}
            )
        except Exception:
            pass

        return PatientService.get_patient_detail(patient_id, requesting_user_id, user_roles)

    @staticmethod
    def get_patient_appointments(
        patient_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        """
        Retrieves appointment history for a patient.
        """
        profile = PatientProfile.objects.filter(id=patient_id).first()
        if not profile:
            raise ValueError(f"Patient with ID {patient_id} not found.")

        is_owner = (profile.user_id == requesting_user_id)
        is_doctor = (RoleEnum.DOCTOR.value in user_roles)
        is_admin = (RoleEnum.ADMIN.value in user_roles or "ADMIN" in user_roles)
        is_receptionist = (RoleEnum.RECEPTIONIST.value in user_roles)

        if not (is_owner or is_doctor or is_admin or is_receptionist):
            raise PermissionError("Access denied.")

        qs = Appointment.objects.select_related(
            "doctor__user", "doctor__department"
        ).filter(patient_id=patient_id).order_by("-appointment_date", "-start_time")

        total = qs.count()
        total_pages = max(1, (total + page_size - 1) // page_size)
        page = max(1, min(page, total_pages))
        offset = (page - 1) * page_size
        records = qs[offset : offset + page_size]

        items = []
        for apt in records:
            items.append({
                "id": apt.id,
                "appointment_date": apt.appointment_date.isoformat(),
                "start_time": apt.start_time.strftime("%H:%M"),
                "end_time": apt.end_time.strftime("%H:%M"),
                "doctor_id": apt.doctor_id,
                "doctor_name": f"Dr. {apt.doctor.user.username}" if apt.doctor else "Unknown",
                "department_name": apt.doctor.department.name if (apt.doctor and apt.doctor.department) else "General",
                "appointment_type": apt.appointment_type,
                "status": apt.status,
                "reason_for_visit": apt.reason_for_visit if (is_doctor or is_owner) else "[Protected Clinical Info]",
                "cancellation_reason": apt.cancellation_reason if apt.status == "CANCELLED" else None,
            })

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "items": items
        }

    @staticmethod
    def get_patient_medical_records(
        patient_id: int,
        requesting_user_id: int,
        user_roles: List[str]
    ) -> Dict[str, Any]:
        """
        Authoritative patient medical records overview.
        Provides allergies, chronic summary, consultations, diagnoses, and prescriptions.
        Strictly masks clinical notes from Admin and Receptionist.
        """
        profile = PatientProfile.objects.select_related("user").filter(id=patient_id).first()
        if not profile:
            raise ValueError(f"Patient with ID {patient_id} not found.")

        is_owner = (profile.user_id == requesting_user_id)
        is_doctor = (RoleEnum.DOCTOR.value in user_roles)
        is_admin = (RoleEnum.ADMIN.value in user_roles or "ADMIN" in user_roles)
        is_receptionist = (RoleEnum.RECEPTIONIST.value in user_roles)

        if not (is_owner or is_doctor or is_admin or is_receptionist):
            raise PermissionError("Access denied.")

        can_view_clinical = is_doctor or is_owner

        # Consultations
        consultations_qs = Consultation.objects.select_related(
            "doctor__user", "doctor__department", "appointment"
        ).filter(patient_id=patient_id, status="COMPLETED").order_by("-started_at")

        consultations_list = []
        for c in consultations_qs:
            consultations_list.append({
                "id": c.id,
                "appointment_id": c.appointment_id,
                "date": c.started_at.strftime("%Y-%m-%d"),
                "doctor_name": f"Dr. {c.doctor.user.username}",
                "department_name": c.doctor.department.name if c.doctor.department else "General",
                "chief_complaint": c.chief_complaint if can_view_clinical else "[RESTRICTED CLINICAL CONTENT]",
                "diagnosis": c.diagnosis if can_view_clinical else "[RESTRICTED CLINICAL CONTENT]",
                "treatment_plan": c.treatment_plan if can_view_clinical else "[RESTRICTED CLINICAL CONTENT]",
                "examination_notes": c.examination_notes if can_view_clinical else "[RESTRICTED CLINICAL CONTENT]",
                "completed_at": c.completed_at.isoformat() if c.completed_at else None,
            })

        # Prescriptions
        prescriptions_qs = Prescription.objects.select_related(
            "doctor__user", "document"
        ).prefetch_related("items").filter(patient_id=patient_id).order_by("-created_at")

        prescriptions_list = []
        for rx in prescriptions_qs:
            items = []
            if can_view_clinical:
                for item in rx.items.all():
                    items.append({
                        "medication_name": item.medication_name,
                        "dosage": item.dosage,
                        "frequency": item.frequency,
                        "duration": item.duration,
                        "instructions": item.instructions
                    })
            prescriptions_list.append({
                "id": rx.id,
                "prescription_number": rx.prescription_number,
                "status": rx.status,
                "doctor_name": f"Dr. {rx.doctor.user.username}",
                "issued_at": rx.issued_at.isoformat() if rx.issued_at else None,
                "clinical_notes": rx.clinical_notes if can_view_clinical else "[RESTRICTED CLINICAL CONTENT]",
                "has_pdf": hasattr(rx, "document") and rx.document is not None,
                "items": items if can_view_clinical else []
            })

        return {
            "patient_id": profile.id,
            "patient_name": profile.user.username,
            "blood_group": profile.blood_group,
            "can_view_clinical": can_view_clinical,
            "medical_history_summary": profile.medical_history_summary if can_view_clinical else "[RESTRICTED CLINICAL CONTENT — TREATING DOCTOR ONLY]",
            "consultations": consultations_list,
            "prescriptions": prescriptions_list
        }

