"""
Prescription Service
Encapsulates electronic prescription creation, medication item validation,
atomic issuance, immutable issuance protection, cancellation, and queries.
"""

import uuid
from datetime import datetime, timezone, date
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from app.core.security import RoleEnum
from app.models.prescription import Prescription, PrescriptionItem, PrescriptionStatusEnum
from app.repositories.consultation_repository import ConsultationRepository
from app.repositories.prescription_repository import PrescriptionRepository
from app.services.clinical_audit_service import ClinicalAuditService


class PrescriptionService:
    """Centralized electronic prescription lifecycle management."""

    @staticmethod
    def create_prescription_draft(
        db: Session,
        consultation_id: int,
        clinical_notes: str,
        items: List[Dict[str, Any]],
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Creates a new draft prescription associated with an active consultation.
        """
        roles_set = {r.upper() for r in user_roles}
        if RoleEnum.DOCTOR.value not in roles_set:
            raise PermissionError("Access Denied: Only medical doctors can create prescriptions.")

        c = ConsultationRepository.get_by_id(db, consultation_id)
        if not c:
            raise ValueError(f"Consultation with ID {consultation_id} not found.")

        is_assigned_doctor = (
            c.doctor_id == requesting_user_id
            or (getattr(c, "doctor", None) and getattr(c.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_assigned_doctor:
            raise PermissionError("Access Denied: You are not the authorized doctor for this consultation.")

        if not items:
            raise ValueError("Prescription must contain at least one medication item.")

        PrescriptionService._validate_items_payload(items)

        # Generate unique prescription number: RX-YYYYMMDD-<uuid8>
        today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        short_id = uuid.uuid4().hex[:8].upper()
        prescription_number = f"RX-{today_str}-{short_id}"

        rx = PrescriptionRepository.create(
            db=db,
            consultation_id=consultation_id,
            patient_id=c.patient_id,
            doctor_id=c.doctor_id,
            prescription_number=prescription_number,
            clinical_notes=clinical_notes,
            status=PrescriptionStatusEnum.DRAFT.value,
        )

        PrescriptionRepository.add_items(db, rx.id, items)

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_CREATE",
            resource_type="Prescription",
            resource_id=str(rx.id),
            actor_id=requesting_user_id,
            actor_username=c.doctor.user.username if getattr(c, "doctor", None) and getattr(c.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=c.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"prescription_number": prescription_number, "items_count": len(items)},
        )

        full_record = PrescriptionRepository.get_by_id(db, rx.id) or rx
        return PrescriptionService._serialize_prescription(full_record)

    @staticmethod
    def update_prescription_draft(
        db: Session,
        prescription_id: int,
        clinical_notes: Optional[str],
        items: Optional[List[Dict[str, Any]]],
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Updates an existing draft prescription and replaces line items.
        Modifications blocked once prescription is ISSUED or CANCELLED.
        """
        p = PrescriptionRepository.get_by_id_for_update(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        is_prescribing_doctor = (
            p.doctor_id == requesting_user_id
            or (getattr(p, "doctor", None) and getattr(p.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_prescribing_doctor:
            raise PermissionError("Access Denied: You are not the prescribing doctor for this prescription.")

        if p.status != PrescriptionStatusEnum.DRAFT.value:
            raise ValueError(f"Cannot modify prescription: current status is '{p.status}'. Issued prescriptions are immutable.")

        if items is not None:
            if not items:
                raise ValueError("Prescription must contain at least one medication item.")
            PrescriptionService._validate_items_payload(items)
            PrescriptionRepository.delete_items(db, p.id)
            PrescriptionRepository.add_items(db, p.id, items)

        updated = PrescriptionRepository.update_draft(db, p, clinical_notes)

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_UPDATE",
            resource_type="Prescription",
            resource_id=str(p.id),
            actor_id=requesting_user_id,
            actor_username=p.doctor.user.username if getattr(p, "doctor", None) and getattr(p.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"prescription_number": p.prescription_number},
        )

        full_record = PrescriptionRepository.get_by_id(db, updated.id) or updated
        return PrescriptionService._serialize_prescription(full_record)

    @staticmethod
    def issue_prescription(
        db: Session,
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Formally issues an electronic prescription.
        Idempotent: if already ISSUED, returns existing issued record without error.
        Once issued, locked against further edits.
        """
        p = PrescriptionRepository.get_by_id_for_update(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        is_prescribing_doctor = (
            p.doctor_id == requesting_user_id
            or (getattr(p, "doctor", None) and getattr(p.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_prescribing_doctor:
            raise PermissionError("Access Denied: You are not the prescribing doctor for this prescription.")

        if p.status == PrescriptionStatusEnum.ISSUED.value:
            full_record = PrescriptionRepository.get_by_id(db, p.id) or p
            return PrescriptionService._serialize_prescription(full_record)

        if p.status == PrescriptionStatusEnum.CANCELLED.value:
            raise ValueError("Cannot issue a prescription that has been cancelled.")

        if not p.items:
            raise ValueError("Cannot issue an empty prescription with no medication items.")

        issued = PrescriptionRepository.issue(db, p)

        # 1. Generate tamper-evident ReportLab PDF document with SHA-256 integrity hash
        try:
            from app.services.prescription_document_service import PrescriptionDocumentService
            PrescriptionDocumentService.generate_prescription_document(
                db=db,
                prescription_id=issued.id,
                requesting_user_id=requesting_user_id,
                user_roles=user_roles,
                ip_address=ip_address,
            )
        except Exception as exc:
            logger.warning(f"PDF auto-generation during prescription issuance failed for #{issued.id}: {exc}")

        # 2. Dispatch event to Notification Service (non-blocking)
        try:
            from app.services.notification_client import notification_client
            pat_user = p.patient.user.username if getattr(p, "patient", None) and getattr(p.patient, "user", None) else f"Patient #{p.patient_id}"
            doc_user = f"Dr. {p.doctor.user.username}" if getattr(p, "doctor", None) and getattr(p.doctor, "user", None) else f"Doctor #{p.doctor_id}"
            notification_client.send_prescription_issued_event(
                prescription_id=issued.id,
                prescription_number=p.prescription_number,
                patient_id=p.patient_id,
                doctor_id=p.doctor_id,
                patient_name=pat_user,
                doctor_name=doc_user,
            )
        except Exception as exc:
            logger.warning(f"Notification event dispatch failed for prescription #{issued.id}: {exc}")

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_ISSUE",
            resource_type="Prescription",
            resource_id=str(issued.id),
            actor_id=requesting_user_id,
            actor_username=p.doctor.user.username if getattr(p, "doctor", None) and getattr(p.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"prescription_number": p.prescription_number},
        )

        full_record = PrescriptionRepository.get_by_id(db, issued.id) or issued
        return PrescriptionService._serialize_prescription(full_record)

    @staticmethod
    def cancel_prescription(
        db: Session,
        prescription_id: int,
        reason: str,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cancels an issued or draft prescription with an audited cancellation reason.
        """
        if not reason.strip():
            raise ValueError("A clear reason for prescription cancellation must be provided.")

        p = PrescriptionRepository.get_by_id_for_update(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        is_prescribing_doctor = (
            p.doctor_id == requesting_user_id
            or (getattr(p, "doctor", None) and getattr(p.doctor, "user_id", None) == requesting_user_id)
        )
        if not is_prescribing_doctor:
            raise PermissionError("Access Denied: Only the prescribing doctor can cancel this prescription.")

        if p.status == PrescriptionStatusEnum.CANCELLED.value:
            raise ValueError("Prescription is already cancelled.")

        cancelled = PrescriptionRepository.cancel(db, p, reason, requesting_user_id)

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_CANCEL",
            resource_type="Prescription",
            resource_id=str(cancelled.id),
            actor_id=requesting_user_id,
            actor_username=p.doctor.user.username if getattr(p, "doctor", None) and getattr(p.doctor, "user", None) else "",
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"prescription_number": p.prescription_number, "reason": reason},
        )

        full_record = PrescriptionRepository.get_by_id(db, cancelled.id) or cancelled
        return PrescriptionService._serialize_prescription(full_record)

    @staticmethod
    def get_prescription(
        db: Session,
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Retrieves prescription details with object-level authorization.
        Patients cannot view DRAFT prescriptions.
        """
        p = PrescriptionRepository.get_by_id(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        # Resolve patient and doctor user IDs if profiles table exists in session
        patient_user_id = None
        doctor_user_id = None
        try:
            from app.models.external import PatientProfile, DoctorProfile
            pat = db.get(PatientProfile, p.patient_id)
            if pat:
                patient_user_id = pat.user_id
            doc = db.get(DoctorProfile, p.doctor_id)
            if doc:
                doctor_user_id = doc.user_id
        except Exception:
            pass

        is_patient = (
            (patient_user_id is not None and patient_user_id == requesting_user_id)
            or (getattr(p, "patient", None) and getattr(p.patient, "user_id", None) == requesting_user_id)
            or (patient_user_id is None and p.patient_id == requesting_user_id)
        )
        is_doctor = (
            p.doctor_id == requesting_user_id
            or (doctor_user_id is not None and doctor_user_id == requesting_user_id)
            or (getattr(p, "doctor", None) and getattr(p.doctor, "user_id", None) == requesting_user_id)
        )

        if not (is_patient or is_doctor):
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PRESCRIPTION_READ",
                resource_type="Prescription",
                resource_id=str(prescription_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the patient nor prescribing doctor"},
            )
            raise PermissionError("Access Denied: You do not have permission to view this prescription.")

        if not is_doctor and is_patient and p.status == PrescriptionStatusEnum.DRAFT.value:
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PRESCRIPTION_READ",
                resource_type="Prescription",
                resource_id=str(prescription_id),
                actor_id=requesting_user_id,
                actor_role=RoleEnum.PATIENT.value,
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Patient attempted to access draft prescription"},
            )
            raise PermissionError("Access Denied: Draft prescriptions cannot be viewed by patients.")

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_READ",
            resource_type="Prescription",
            resource_id=str(prescription_id),
            actor_id=requesting_user_id,
            actor_role=RoleEnum.PATIENT.value if is_patient else RoleEnum.DOCTOR.value,
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
        )

        return PrescriptionService._serialize_prescription(p)

    @staticmethod
    def list_prescriptions(
        db: Session,
        requesting_user_id: int,
        user_roles: List[str],
        patient_id: Optional[int] = None,
        doctor_id: Optional[int] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        ip_address: Optional[str] = None,
    ) -> Tuple[int, List[Dict[str, Any]]]:
        """
        Lists prescriptions scoped to caller's permitted role.
        """
        roles_set = {r.upper() for r in user_roles}
        if RoleEnum.RECEPTIONIST.value in roles_set or (RoleEnum.ADMIN.value in roles_set and RoleEnum.DOCTOR.value not in roles_set):
            raise PermissionError("Access Denied: Administrative and receptionist roles cannot access clinical prescriptions.")

        exclude_drafts = False
        scoped_patient_id = patient_id
        scoped_doctor_id = doctor_id

        if RoleEnum.PATIENT.value in roles_set:
            exclude_drafts = True
        elif RoleEnum.DOCTOR.value in roles_set:
            pass
        else:
            raise PermissionError("Access Denied: Only patients and doctors can list clinical prescriptions.")

        offset = (page - 1) * page_size
        total, items = PrescriptionRepository.list_prescriptions(
            db=db,
            patient_id=scoped_patient_id,
            doctor_id=scoped_doctor_id,
            status=status,
            exclude_drafts=exclude_drafts,
            limit=page_size,
            offset=offset,
        )

        return total, [PrescriptionService._serialize_prescription(p) for p in items]

    @staticmethod
    def _validate_items_payload(items: List[Dict[str, Any]]) -> None:
        """Validates that medication items have all required clinical fields."""
        required = ["medication_name", "dosage", "frequency", "duration", "quantity"]
        for idx, item in enumerate(items):
            for field in required:
                val = item.get(field)
                if not val or not str(val).strip():
                    raise ValueError(f"Prescription item #{idx + 1} is missing required field '{field}'.")

    @staticmethod
    def _serialize_prescription(p: Prescription) -> Dict[str, Any]:
        """Serializes a prescription record and its items."""
        items = [
            {
                "id": item.id,
                "medication_name": item.medication_name,
                "strength": item.strength or "",
                "dosage": item.dosage,
                "route": item.route or "Oral",
                "frequency": item.frequency,
                "duration": item.duration,
                "quantity": item.quantity,
                "instructions": item.instructions or "",
            }
            for item in getattr(p, "items", [])
        ]

        doc_info = None
        doc = getattr(p, "document", None)
        if doc:
            doc_info = {
                "document_uuid": str(doc.document_uuid),
                "file_size_bytes": doc.file_size_bytes,
                "generated_at": doc.generated_at.isoformat() if doc.generated_at else None,
            }

        patient_name = p.patient.user.username if getattr(p, "patient", None) and getattr(p.patient, "user", None) else f"Patient #{p.patient_id}"
        doctor_name = f"Dr. {p.doctor.user.username}" if getattr(p, "doctor", None) and getattr(p.doctor, "user", None) else f"Doctor #{p.doctor_id}"

        return {
            "id": p.id,
            "consultation_id": p.consultation_id,
            "patient_id": p.patient_id,
            "patient_name": patient_name,
            "doctor_id": p.doctor_id,
            "doctor_name": doctor_name,
            "prescription_number": p.prescription_number,
            "status": p.status,
            "clinical_notes": p.clinical_notes or "",
            "issued_at": p.issued_at.isoformat() if p.issued_at else None,
            "cancellation_reason": p.cancellation_reason or "",
            "cancelled_at": p.cancelled_at.isoformat() if p.cancelled_at else None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            "items": items,
            "document": doc_info,
        }

