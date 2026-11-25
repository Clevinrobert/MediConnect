"""
Consultation Service
Encapsulates clinical encounter lifecycles, draft note auto-saves,
consultation finalization, immutable amendments, and patient history queries.
"""

from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from app.core.security import RoleEnum
from app.models.consultation import Consultation, ConsultationAmendment, ConsultationStatusEnum
from app.repositories.consultation_repository import ConsultationRepository
from app.repositories.prescription_repository import PrescriptionRepository
from app.services.clinical_audit_service import ClinicalAuditService
from app.services.appointment_client import appointment_client
from app.repositories.outbox_repository import OutboxRepository
from app.services.outbox_dispatcher import OutboxDispatcher


class ConsultationService:
    """Clinical consultation encounter and medical history management."""

    @staticmethod
    def start_consultation(
        db: Session,
        appointment_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Starts a clinical consultation for an appointment.
        Idempotent: if consultation already exists, returns existing record.
        Strictly restricted to the assigned treating doctor.
        Synchronizes appointment status to IN_PROGRESS.
        """
        roles_set = {r.upper() for r in user_roles}
        if RoleEnum.DOCTOR.value not in roles_set:
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="CONSULTATION_START",
                resource_type="Appointment",
                resource_id=str(appointment_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Non-doctor role attempted to start consultation"},
            )
            raise PermissionError("Access Denied: Only medical doctors can start clinical consultations.")

        apt = appointment_client.get_appointment(appointment_id)
        if not apt:
            raise ValueError(f"Appointment with ID {appointment_id} not found.")

        if apt.get("status") == "CANCELLED":
            raise ValueError("Cannot start a consultation for a cancelled appointment.")

        # Check assigned doctor (matching doctor_id or doctor_user_id)
        assigned_doc_id = apt.get("doctor_id")
        assigned_user_id = apt.get("doctor_user_id", assigned_doc_id)
        if requesting_user_id not in (assigned_doc_id, assigned_user_id):
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="CONSULTATION_START",
                resource_type="Appointment",
                resource_id=str(appointment_id),
                actor_id=requesting_user_id,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=apt.get("patient_id"),
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Doctor is not assigned to this appointment"},
            )
            raise PermissionError("Access Denied: You are not the assigned doctor for this appointment.")

        # Idempotency check: if consultation already exists, return existing record
        existing = ConsultationRepository.get_by_appointment_id(db, appointment_id)
        if existing:
            # Re-attempt synchronization to Appointment Service in case previous call failed
            appointment_client.sync_clinical_status(
                appointment_id=appointment_id,
                status="IN_PROGRESS",
                doctor_id=assigned_doc_id,
                consultation_id=existing.id,
            )
            return ConsultationService._serialize_consultation(existing)

        # Create new consultation
        consultation = ConsultationRepository.create(
            db=db,
            appointment_id=appointment_id,
            patient_id=apt.get("patient_id"),
            doctor_id=assigned_doc_id,
            chief_complaint=apt.get("reason_for_visit") or "",
            status=ConsultationStatusEnum.IN_PROGRESS.value,
        )

        # Persist transactional outbox entry for durable status synchronization
        outbox_entry = OutboxRepository.create(
            db=db,
            appointment_id=appointment_id,
            consultation_id=consultation.id,
            target_status="IN_PROGRESS",
            doctor_id=assigned_doc_id,
        )

        # Synchronize appointment status via internal API (dispatch from outbox)
        OutboxDispatcher.dispatch_record(db, outbox_entry)

        # Audit event
        ClinicalAuditService.log_clinical_event(
            db=db,
            action="CONSULTATION_START",
            resource_type="Consultation",
            resource_id=str(consultation.id),
            actor_id=requesting_user_id,
            actor_username="",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=apt.get("patient_id"),
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"appointment_id": appointment_id},
        )

        # Refetch with relationships
        full_record = ConsultationRepository.get_by_id(db, consultation.id) or consultation
        return ConsultationService._serialize_consultation(full_record)

    @staticmethod
    def save_consultation_draft(
        db: Session,
        consultation_id: int,
        chief_complaint: str,
        examination_notes: str,
        diagnosis: str,
        treatment_plan: str,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Saves work-in-progress clinical consultation notes.
        Cannot modify completed consultations.
        """
        c = ConsultationRepository.get_by_id_for_update(db, consultation_id)
        if not c:
            raise ValueError(f"Consultation with ID {consultation_id} not found.")

        is_assigned_doctor = (
            c.doctor_id == requesting_user_id
            or (getattr(c, "doctor", None) and getattr(c.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_assigned_doctor:
            raise PermissionError("Access Denied: You are not the treating doctor for this consultation.")

        if c.status == ConsultationStatusEnum.COMPLETED.value:
            raise ValueError("Cannot modify a completed consultation. Use amendments to record clinical addenda.")

        updated = ConsultationRepository.update_draft(
            db=db,
            consultation=c,
            chief_complaint=chief_complaint,
            examination_notes=examination_notes,
            diagnosis=diagnosis,
            treatment_plan=treatment_plan,
        )

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="CONSULTATION_UPDATE",
            resource_type="Consultation",
            resource_id=str(c.id),
            actor_id=requesting_user_id,
            actor_username=c.doctor.user.username if getattr(c, "doctor", None) and getattr(c.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=c.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"status": c.status},
        )

        full_record = ConsultationRepository.get_by_id(db, updated.id) or updated
        return ConsultationService._serialize_consultation(full_record)

    @staticmethod
    def complete_consultation(
        db: Session,
        consultation_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Finalizes and permanently locks a clinical consultation.
        Synchronizes appointment status to COMPLETED via Appointment Service.
        """
        c = ConsultationRepository.get_by_id_for_update(db, consultation_id)
        if not c:
            raise ValueError(f"Consultation with ID {consultation_id} not found.")

        is_assigned_doctor = (
            c.doctor_id == requesting_user_id
            or (getattr(c, "doctor", None) and getattr(c.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_assigned_doctor:
            raise PermissionError("Access Denied: You are not the treating doctor for this consultation.")

        if c.status == ConsultationStatusEnum.COMPLETED.value:
            # Idempotent completion
            full_record = ConsultationRepository.get_by_id(db, c.id) or c
            return ConsultationService._serialize_consultation(full_record)

        completed = ConsultationRepository.complete(db, c)

        # Persist transactional outbox entry for durable status synchronization
        outbox_entry = OutboxRepository.create(
            db=db,
            appointment_id=completed.appointment_id,
            consultation_id=completed.id,
            target_status="COMPLETED",
            doctor_id=completed.doctor_id,
        )

        # Synchronize appointment status via internal API (dispatch from outbox)
        OutboxDispatcher.dispatch_record(db, outbox_entry)

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="CONSULTATION_COMPLETE",
            resource_type="Consultation",
            resource_id=str(completed.id),
            actor_id=requesting_user_id,
            actor_username=c.doctor.user.username if getattr(c, "doctor", None) and getattr(c.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=completed.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"appointment_id": completed.appointment_id},
        )

        full_record = ConsultationRepository.get_by_id(db, completed.id) or completed
        return ConsultationService._serialize_consultation(full_record)

    @staticmethod
    def add_amendment(
        db: Session,
        consultation_id: int,
        amendment_note: str,
        reason: str,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Appends an immutable clinical addendum to a completed consultation.
        """
        if not amendment_note.strip():
            raise ValueError("Amendment note content cannot be empty.")
        if not reason.strip():
            raise ValueError("A clear reason for the clinical amendment must be provided.")

        c = ConsultationRepository.get_by_id(db, consultation_id)
        if not c:
            raise ValueError(f"Consultation with ID {consultation_id} not found.")

        is_assigned_doctor = (
            c.doctor_id == requesting_user_id
            or (getattr(c, "doctor", None) and getattr(c.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_assigned_doctor:
            raise PermissionError("Access Denied: Only the treating doctor can add amendments to this consultation.")

        if c.status != ConsultationStatusEnum.COMPLETED.value:
            raise ValueError("Amendments can only be added to completed consultations. Edit the active draft instead.")

        amendment = ConsultationRepository.create_amendment(
            db=db,
            consultation_id=consultation_id,
            amended_by_id=requesting_user_id,
            amendment_note=amendment_note,
            reason=reason,
        )

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="CONSULTATION_AMENDMENT",
            resource_type="ConsultationAmendment",
            resource_id=str(amendment.id),
            actor_id=requesting_user_id,
            actor_username=c.doctor.user.username if getattr(c, "doctor", None) and getattr(c.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=c.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"consultation_id": c.id, "reason": reason},
        )

        return {
            "id": amendment.id,
            "consultation_id": amendment.consultation_id,
            "amended_by_name": c.doctor.user.username if getattr(c, "doctor", None) and getattr(c.doctor, "user", None) else f"User #{requesting_user_id}",
            "amendment_note": amendment.amendment_note,
            "reason": amendment.reason,
            "created_at": amendment.created_at.isoformat() if amendment.created_at else None,
        }

    @staticmethod
    def get_consultation(
        db: Session,
        consultation_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Retrieves consultation details with object-level authorization.
        Only the owning patient or the treating doctor may access.
        """
        c = ConsultationRepository.get_by_id(db, consultation_id)
        if not c:
            raise ValueError(f"Consultation with ID {consultation_id} not found.")

        # Resolve patient and doctor user IDs if profiles table exists in session
        patient_user_id = None
        doctor_user_id = None
        try:
            from app.models.external import PatientProfile, DoctorProfile
            pat = db.get(PatientProfile, c.patient_id)
            if pat:
                patient_user_id = pat.user_id
            doc = db.get(DoctorProfile, c.doctor_id)
            if doc:
                doctor_user_id = doc.user_id
        except Exception:
            pass

        is_patient = (
            c.patient_id == requesting_user_id
            or (patient_user_id is not None and patient_user_id == requesting_user_id)
            or (getattr(c, "patient", None) and getattr(c.patient, "user_id", None) == requesting_user_id)
        )
        is_doctor = (
            c.doctor_id == requesting_user_id
            or (doctor_user_id is not None and doctor_user_id == requesting_user_id)
            or (getattr(c, "doctor", None) and getattr(c.doctor, "user_id", None) == requesting_user_id)
        )

        if not (is_patient or is_doctor):
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="CONSULTATION_READ",
                resource_type="Consultation",
                resource_id=str(consultation_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the patient nor the treating doctor"},
            )
            raise PermissionError("Access Denied: You do not have permission to view this clinical consultation.")

        # Privacy boundary: Patient cannot view incomplete/draft consultations
        if not is_doctor and is_patient and c.status != ConsultationStatusEnum.COMPLETED.value:
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="CONSULTATION_READ",
                resource_type="Consultation",
                resource_id=str(consultation_id),
                actor_id=requesting_user_id,
                actor_role=RoleEnum.PATIENT.value,
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Patient attempted to access an incomplete clinical consultation."},
            )
            raise PermissionError("Access Denied: In-progress clinical consultations cannot be viewed by patients.")

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="CONSULTATION_READ",
            resource_type="Consultation",
            resource_id=str(consultation_id),
            actor_id=requesting_user_id,
            actor_role=RoleEnum.PATIENT.value if is_patient else RoleEnum.DOCTOR.value,
            patient_id=c.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
        )

        return ConsultationService._serialize_consultation(c)

    @staticmethod
    def get_patient_clinical_history(
        db: Session,
        patient_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        page: int = 1,
        page_size: int = 20,
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Retrieves a patient's historical completed consultations and issued prescriptions.
        Receptionists and Administrators are strictly denied access.
        """
        roles_set = {r.upper() for r in user_roles}
        if RoleEnum.RECEPTIONIST.value in roles_set or (RoleEnum.ADMIN.value in roles_set and RoleEnum.DOCTOR.value not in roles_set):
            raise PermissionError("Access Denied: Administrative and receptionist roles cannot access clinical medical history.")

        # Check authorization: owning patient or authorized doctor
        is_patient_owner = False
        is_treating_doctor = False

        total_cons, consultations = ConsultationRepository.list_patient_consultations(
            db=db, patient_id=patient_id, status=ConsultationStatusEnum.COMPLETED.value, page=page, page_size=page_size
        )

        # Prescriptions
        total_rx, prescriptions = PrescriptionRepository.list_prescriptions(
            db=db, patient_id=patient_id, exclude_drafts=True, limit=20, offset=0
        )

        # Check if caller is patient owner
        patient_user_id = None
        try:
            from app.models.external import PatientProfile
            pat = db.get(PatientProfile, patient_id)
            if pat:
                patient_user_id = pat.user_id
        except Exception:
            pass

        if (
            patient_id == requesting_user_id
            or (patient_user_id is not None and patient_user_id == requesting_user_id)
            or (consultations and getattr(consultations[0], "patient", None) and getattr(consultations[0].patient, "user_id", None) == requesting_user_id)
            or (prescriptions and getattr(prescriptions[0], "patient", None) and getattr(prescriptions[0].patient, "user_id", None) == requesting_user_id)
        ):
            is_patient_owner = True
        elif RoleEnum.DOCTOR.value in roles_set:
            is_treating_doctor = True

        if not (is_patient_owner or is_treating_doctor):
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PATIENT_HISTORY_READ",
                resource_type="PatientHistory",
                resource_id=str(patient_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "No authorized patient ownership or doctor care relationship"},
            )
            raise PermissionError("Access Denied: You are not authorized to view this patient's clinical medical history.")

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PATIENT_HISTORY_READ",
            resource_type="PatientHistory",
            resource_id=str(patient_id),
            actor_id=requesting_user_id,
            actor_role=RoleEnum.PATIENT.value if is_patient_owner else RoleEnum.DOCTOR.value,
            patient_id=patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"page": page, "page_size": page_size},
        )

        patient_name = (
            consultations[0].patient.user.username
            if consultations and getattr(consultations[0], "patient", None) and getattr(consultations[0].patient, "user", None)
            else f"Patient #{patient_id}"
        )

        return {
            "patient_id": patient_id,
            "patient_name": patient_name,
            "total_consultations": total_cons,
            "page": page,
            "page_size": page_size,
            "consultations": [
                {
                    "id": c.id,
                    "appointment_id": c.appointment_id,
                    "doctor_name": (
                        f"Dr. {c.doctor.user.username}"
                        if getattr(c, "doctor", None) and getattr(c.doctor, "user", None)
                        else f"Doctor #{c.doctor_id}"
                    ),
                    "department_name": "General",
                    "started_at": c.started_at.isoformat() if c.started_at else None,
                    "completed_at": c.completed_at.isoformat() if c.completed_at else None,
                    "chief_complaint": c.chief_complaint,
                    "examination_notes": c.examination_notes,
                    "diagnosis": c.diagnosis,
                    "treatment_plan": c.treatment_plan,
                    "amendments": [
                        {
                            "id": a.id,
                            "amended_by_name": a.amended_by.username if a.amended_by else f"User #{a.amended_by_id}",
                            "amendment_note": a.amendment_note,
                            "reason": a.reason,
                            "created_at": a.created_at.isoformat() if a.created_at else None,
                        }
                        for a in c.amendments
                    ],
                }
                for c in consultations
            ],
            "prescriptions": [
                {
                    "id": p.id,
                    "prescription_number": p.prescription_number,
                    "doctor_name": (
                        f"Dr. {p.doctor.user.username}"
                        if getattr(p, "doctor", None) and getattr(p.doctor, "user", None)
                        else f"Doctor #{p.doctor_id}"
                    ),
                    "status": p.status,
                    "created_at": p.created_at.isoformat() if p.created_at else None,
                    "issued_at": p.issued_at.isoformat() if p.issued_at else None,
                    "items_count": len(p.items),
                    "medications": [item.medication_name for item in p.items],
                }
                for p in prescriptions
            ],
        }

    @staticmethod
    def _serialize_consultation(c: Consultation) -> Dict[str, Any]:
        """Serializes a consultation model with nested amendments and prescriptions."""
        amendments = [
            {
                "id": a.id,
                "amended_by_name": a.amended_by.username if getattr(a, "amended_by", None) else f"User #{a.amended_by_id}",
                "amendment_note": a.amendment_note,
                "reason": a.reason,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in getattr(c, "amendments", [])
        ]

        prescriptions = [
            {
                "id": p.id,
                "prescription_number": p.prescription_number,
                "status": p.status,
                "issued_at": p.issued_at.isoformat() if p.issued_at else None,
                "items_count": len(getattr(p, "items", [])),
            }
            for p in getattr(c, "prescriptions", [])
        ]

        patient_name = c.patient.user.username if getattr(c, "patient", None) and getattr(c.patient, "user", None) else f"Patient #{c.patient_id}"
        doctor_name = f"Dr. {c.doctor.user.username}" if getattr(c, "doctor", None) and getattr(c.doctor, "user", None) else f"Doctor #{c.doctor_id}"

        return {
            "id": c.id,
            "appointment_id": c.appointment_id,
            "patient_id": c.patient_id,
            "patient_name": patient_name,
            "doctor_id": c.doctor_id,
            "doctor_name": doctor_name,
            "status": c.status,
            "chief_complaint": c.chief_complaint or "",
            "examination_notes": c.examination_notes or "",
            "diagnosis": c.diagnosis or "",
            "treatment_plan": c.treatment_plan or "",
            "started_at": c.started_at.isoformat() if c.started_at else None,
            "completed_at": c.completed_at.isoformat() if c.completed_at else None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            "amendments": amendments,
            "prescriptions": prescriptions,
        }

    @staticmethod
    def retry_pending_synchronizations(db: Session, limit: int = 50) -> Dict[str, Any]:
        """
        Processes pending transactional outbox records for appointment status synchronization.
        Can be invoked by a background task, reconciliation cron, or health worker.
        """
        return OutboxDispatcher.process_pending_records(db=db, limit=limit)


