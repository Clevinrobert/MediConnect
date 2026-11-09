"""
Consultation Service
Shared business logic for clinical consultations, consultation lifecycle management,
non-destructive amendments, and authorized patient medical history retrieval.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from shared.permissions.rbac import RoleEnum
from shared.services.clinical_audit_service import ClinicalAuditService
from shared.services.notification_service import NotificationService


class ConsultationService:
    """Centralized service for clinical consultations and medical history."""

    @staticmethod
    def start_consultation(
        appointment_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Starts a clinical consultation for an authorized appointment.
        Idempotent: if a consultation already exists for this appointment, returns it.
        Strictly restricted to the assigned treating doctor.
        """
        from apps.core.models import Appointment, Consultation

        if RoleEnum.DOCTOR.value not in user_roles:
            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_START",
                resource_type="Appointment",
                resource_id=str(appointment_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Non-doctor role attempted to start consultation"}
            )
            raise PermissionDenied("Access Denied: Only medical doctors can start clinical consultations.")

        with transaction.atomic():
            apt = Appointment.objects.select_for_update().filter(id=appointment_id).first()
            if not apt:
                raise ValueError(f"Appointment with ID {appointment_id} not found.")

            if apt.status == "CANCELLED":
                raise ValueError("Cannot start a consultation for a cancelled appointment.")

            if apt.doctor.user_id != requesting_user_id:
                ClinicalAuditService.log_clinical_event(
                    action="CONSULTATION_START",
                    resource_type="Appointment",
                    resource_id=str(appointment_id),
                    actor_id=requesting_user_id,
                    actor_role=RoleEnum.DOCTOR.value,
                    patient_id=apt.patient_id,
                    ip_address=ip_address,
                    outcome="DENIED",
                    metadata={"reason": "Doctor is not assigned to this appointment"}
                )
                raise PermissionDenied("Access Denied: You are not the assigned doctor for this appointment.")

            # Idempotency check: if consultation already exists, return existing record
            existing = Consultation.objects.filter(appointment_id=appointment_id).first()
            if existing:
                return ConsultationService._serialize_consultation(existing)

            # Create new consultation
            consultation = Consultation.objects.create(
                appointment=apt,
                patient=apt.patient,
                doctor=apt.doctor,
                status="IN_PROGRESS",
                chief_complaint=apt.reason_for_visit or ""
            )

            # Update appointment status to IN_PROGRESS
            apt.status = "IN_PROGRESS"
            apt.save()

            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_START",
                resource_type="Consultation",
                resource_id=str(consultation.id),
                actor_id=requesting_user_id,
                actor_username=apt.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=apt.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"appointment_id": apt.id}
            )

            return ConsultationService._serialize_consultation(consultation)

    @staticmethod
    def save_consultation_draft(
        consultation_id: int,
        chief_complaint: str,
        examination_notes: str,
        diagnosis: str,
        treatment_plan: str,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Saves consultation draft documentation.
        Cannot directly overwrite a COMPLETED consultation.
        """
        from apps.core.models import Consultation

        with transaction.atomic():
            c = Consultation.objects.select_for_update().filter(id=consultation_id).first()
            if not c:
                raise ValueError(f"Consultation with ID {consultation_id} not found.")

            if c.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: You are not the treating doctor for this consultation.")

            if c.status == "COMPLETED":
                raise ValueError("Cannot modify a completed consultation. Use amendments to record clinical addenda.")

            c.chief_complaint = chief_complaint.strip()
            c.examination_notes = examination_notes.strip()
            c.diagnosis = diagnosis.strip()
            c.treatment_plan = treatment_plan.strip()
            c.save()

            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_UPDATE",
                resource_type="Consultation",
                resource_id=str(c.id),
                actor_id=requesting_user_id,
                actor_username=c.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"status": c.status}
            )

            return ConsultationService._serialize_consultation(c)

    @staticmethod
    def complete_consultation(
        consultation_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Finalizes and locks a clinical consultation.
        Synchronizes appointment status to COMPLETED.
        """
        from apps.core.models import Consultation

        with transaction.atomic():
            c = Consultation.objects.select_for_update().filter(id=consultation_id).first()
            if not c:
                raise ValueError(f"Consultation with ID {consultation_id} not found.")

            if c.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: You are not the treating doctor for this consultation.")

            if c.status == "COMPLETED":
                # Idempotent completion
                return ConsultationService._serialize_consultation(c)

            c.status = "COMPLETED"
            c.completed_at = timezone.now()
            c.save()

            # Update associated appointment
            apt = c.appointment
            apt.status = "COMPLETED"
            apt.save()

            # Post-commit notification hook
            cid = c.id
            transaction.on_commit(lambda ci=cid: NotificationService.notify_consultation_completed(ci))

            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_COMPLETE",
                resource_type="Consultation",
                resource_id=str(c.id),
                actor_id=requesting_user_id,
                actor_username=c.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"appointment_id": apt.id}
            )

            return ConsultationService._serialize_consultation(c)

    @staticmethod
    def add_amendment(
        consultation_id: int,
        amendment_note: str,
        reason: str,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Appends an auditable amendment/addendum to a completed consultation.
        Preserves original notes without overwriting.
        """
        from apps.core.models import Consultation, ConsultationAmendment
        from apps.accounts.models import User

        if not amendment_note.strip():
            raise ValueError("Amendment note content cannot be empty.")
        if not reason.strip():
            raise ValueError("A clear reason for the clinical amendment must be provided.")

        with transaction.atomic():
            c = Consultation.objects.select_for_update().filter(id=consultation_id).first()
            if not c:
                raise ValueError(f"Consultation with ID {consultation_id} not found.")

            if c.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: Only the treating doctor can add amendments to this consultation.")

            if c.status != "COMPLETED":
                raise ValueError("Amendments can only be added to completed consultations. Edit the active draft instead.")

            user = User.objects.get(id=requesting_user_id)
            amendment = ConsultationAmendment.objects.create(
                consultation=c,
                amended_by=user,
                amendment_note=amendment_note.strip(),
                reason=reason.strip()
            )

            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_AMENDMENT",
                resource_type="ConsultationAmendment",
                resource_id=str(amendment.id),
                actor_id=requesting_user_id,
                actor_username=user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"consultation_id": c.id, "reason": reason}
            )

            return {
                "id": amendment.id,
                "consultation_id": amendment.consultation_id,
                "amended_by_name": user.username,
                "amendment_note": amendment.amendment_note,
                "reason": amendment.reason,
                "created_at": amendment.created_at.isoformat(),
            }

    @staticmethod
    def get_consultation(
        consultation_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Retrieves consultation details with strict object-level access verification.
        Only the owning patient or the treating doctor may access.
        """
        from apps.core.models import Consultation

        c = (
            Consultation.objects.select_related("appointment", "patient__user", "doctor__user", "doctor__department")
            .prefetch_related("amendments__amended_by", "prescriptions__items")
            .filter(id=consultation_id)
            .first()
        )
        if not c:
            raise ValueError(f"Consultation with ID {consultation_id} not found.")

        is_patient = c.patient.user_id == requesting_user_id
        is_doctor = c.doctor.user_id == requesting_user_id

        if not (is_patient or is_doctor):
            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_READ",
                resource_type="Consultation",
                resource_id=str(consultation_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the patient nor the treating doctor"}
            )
            raise PermissionDenied("Access Denied: You do not have permission to view this clinical consultation.")

        # Clinical Privacy Boundary: Patients cannot view draft or in-progress clinical encounters
        if is_patient and c.status != "COMPLETED":
            ClinicalAuditService.log_clinical_event(
                action="CONSULTATION_READ",
                resource_type="Consultation",
                resource_id=str(consultation_id),
                actor_id=requesting_user_id,
                actor_role=RoleEnum.PATIENT.value,
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Patient attempted to access an incomplete clinical consultation."}
            )
            raise PermissionDenied("Access Denied: In-progress clinical consultations cannot be viewed by patients.")

        ClinicalAuditService.log_clinical_event(
            action="CONSULTATION_READ",
            resource_type="Consultation",
            resource_id=str(consultation_id),
            actor_id=requesting_user_id,
            actor_role=RoleEnum.PATIENT.value if is_patient else RoleEnum.DOCTOR.value,
            patient_id=c.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS"
        )

        return ConsultationService._serialize_consultation(c)

    @staticmethod
    def get_patient_clinical_history(
        patient_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        page: int = 1,
        page_size: int = 20,
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Retrieves a patient's historical consultations and prescriptions.
        Enforces patient ownership or active care relationship for doctors.
        Receptionists and Administrators are strictly denied.
        """
        from apps.core.models import PatientProfile, Appointment, Consultation, Prescription

        patient = PatientProfile.objects.select_related("user").filter(id=patient_id).first()
        if not patient:
            raise ValueError(f"Patient with ID {patient_id} not found.")

        is_patient_owner = patient.user_id == requesting_user_id
        is_treating_doctor = (
            RoleEnum.DOCTOR.value in user_roles and
            Appointment.objects.filter(doctor__user_id=requesting_user_id, patient_id=patient_id).exists()
        )

        if not (is_patient_owner or is_treating_doctor):
            ClinicalAuditService.log_clinical_event(
                action="PATIENT_HISTORY_READ",
                resource_type="PatientHistory",
                resource_id=str(patient_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "No authorized patient ownership or doctor care relationship"}
            )
            raise PermissionDenied("Access Denied: You are not authorized to view this patient's clinical medical history.")

        # Paginated consultations (completed encounters only)
        offset = (page - 1) * page_size
        consultations_qs = (
            Consultation.objects.filter(patient_id=patient_id, status="COMPLETED")
            .select_related("doctor__user", "doctor__department")
            .prefetch_related("amendments__amended_by")
            .order_by("-started_at")
        )
        total_consultations = consultations_qs.count()
        paged_consultations = consultations_qs[offset: offset + page_size]

        # Prescriptions (exclude DRAFT for patients)
        prescriptions_qs = (
            Prescription.objects.filter(patient_id=patient_id)
            .exclude(status="DRAFT")
            .select_related("doctor__user")
            .prefetch_related("items")
            .order_by("-created_at")
        )

        ClinicalAuditService.log_clinical_event(
            action="PATIENT_HISTORY_READ",
            resource_type="PatientHistory",
            resource_id=str(patient_id),
            actor_id=requesting_user_id,
            actor_role=RoleEnum.PATIENT.value if is_patient_owner else RoleEnum.DOCTOR.value,
            patient_id=patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"page": page, "page_size": page_size}
        )

        return {
            "patient_id": patient.id,
            "patient_name": patient.user.username,
            "total_consultations": total_consultations,
            "page": page,
            "page_size": page_size,
            "consultations": [
                {
                    "id": c.id,
                    "appointment_id": c.appointment_id,
                    "doctor_name": f"Dr. {c.doctor.user.username}",
                    "department_name": c.doctor.department.name if c.doctor.department else "General",
                    "started_at": c.started_at.isoformat(),
                    "completed_at": c.completed_at.isoformat() if c.completed_at else None,
                    "chief_complaint": c.chief_complaint,
                    "examination_notes": c.examination_notes,
                    "diagnosis": c.diagnosis,
                    "treatment_plan": c.treatment_plan,
                    "amendments": [
                        {
                            "id": a.id,
                            "amended_by_name": a.amended_by.username,
                            "amendment_note": a.amendment_note,
                            "reason": a.reason,
                            "created_at": a.created_at.isoformat(),
                        }
                        for a in c.amendments.all()
                    ],
                }
                for c in paged_consultations
            ],
            "prescriptions": [
                {
                    "id": p.id,
                    "prescription_number": p.prescription_number,
                    "doctor_name": f"Dr. {p.doctor.user.username}",
                    "status": p.status,
                    "created_at": p.created_at.isoformat(),
                    "issued_at": p.issued_at.isoformat() if p.issued_at else None,
                    "items_count": p.items.count(),
                    "medications": [item.medication_name for item in p.items.all()]
                }
                for p in prescriptions_qs[:20]
            ]
        }

    @staticmethod
    def _serialize_consultation(c) -> Dict[str, Any]:
        """Serializes a consultation record and its associated amendments and prescriptions."""
        amendments = [
            {
                "id": a.id,
                "amended_by_name": a.amended_by.username,
                "amendment_note": a.amendment_note,
                "reason": a.reason,
                "created_at": a.created_at.isoformat(),
            }
            for a in c.amendments.all()
        ]
        prescriptions = [
            {
                "id": p.id,
                "prescription_number": p.prescription_number,
                "status": p.status,
                "issued_at": p.issued_at.isoformat() if p.issued_at else None,
                "items_count": p.items.count(),
            }
            for p in c.prescriptions.all()
        ]

        return {
            "id": c.id,
            "appointment_id": c.appointment_id,
            "patient_id": c.patient_id,
            "patient_name": c.patient.user.username,
            "doctor_id": c.doctor_id,
            "doctor_name": f"Dr. {c.doctor.user.username}",
            "status": c.status,
            "chief_complaint": c.chief_complaint,
            "examination_notes": c.examination_notes,
            "diagnosis": c.diagnosis,
            "treatment_plan": c.treatment_plan,
            "started_at": c.started_at.isoformat() if c.started_at else None,
            "completed_at": c.completed_at.isoformat() if c.completed_at else None,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
            "amendments": amendments,
            "prescriptions": prescriptions,
        }
