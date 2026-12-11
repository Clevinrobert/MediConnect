"""
Prescription Service
Shared business logic for electronic prescription drafting, item validation,
atomic issuance, immutable issuance protection, and authorized prescription queries.
"""

import uuid
import logging
from datetime import datetime, date
from typing import Optional, Dict, Any, List
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from shared.permissions.rbac import RoleEnum
from shared.services.clinical_audit_service import ClinicalAuditService
from shared.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


class PrescriptionService:
    """Centralized electronic prescription lifecycle management."""

    @staticmethod
    def create_prescription_draft(
        consultation_id: int,
        clinical_notes: str,
        items: List[Dict[str, Any]],
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Creates a new draft prescription associated with an active consultation.
        Validates individual medication items.
        """
        from apps.core.models import Consultation, Prescription, PrescriptionItem

        if RoleEnum.DOCTOR.value not in user_roles:
            raise PermissionDenied("Access Denied: Only medical doctors can create prescriptions.")

        with transaction.atomic():
            c = Consultation.objects.select_for_update().filter(id=consultation_id).first()
            if not c:
                raise ValueError(f"Consultation with ID {consultation_id} not found.")

            if c.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: You are not the authorized doctor for this consultation.")

            # Validate items
            if not items:
                raise ValueError("Prescription must contain at least one medication item.")

            PrescriptionService._validate_items_payload(items)

            # Duplicate Prevention & Idempotency: Check if active ISSUED prescription already exists for this consultation
            existing_issued = Prescription.objects.filter(consultation=c, status="ISSUED").first()
            if existing_issued:
                raise ValueError(
                    f"An active prescription (#{existing_issued.prescription_number}) already exists for this consultation. "
                    "Cannot create a duplicate prescription without cancelling the existing issued prescription."
                )

            # Reuse existing draft if present to prevent multiple redundant drafts on the same encounter
            existing_draft = Prescription.objects.filter(consultation=c, status="DRAFT").first()
            if existing_draft:
                return PrescriptionService.update_prescription_draft(
                    prescription_id=existing_draft.id,
                    clinical_notes=clinical_notes,
                    items=items,
                    requesting_user_id=requesting_user_id,
                    user_roles=user_roles,
                    ip_address=ip_address
                )

            # Generate collision-safe unique prescription number: RX-YYYYMMDD-<short-uuid>
            today_str = timezone.localdate().strftime("%Y%m%d") if hasattr(timezone, "localdate") else date.today().strftime("%Y%m%d")
            short_id = uuid.uuid4().hex[:8].upper()
            prescription_number = f"RX-{today_str}-{short_id}"

            prescription = Prescription.objects.create(
                consultation=c,
                patient=c.patient,
                doctor=c.doctor,
                prescription_number=prescription_number,
                status="DRAFT",
                clinical_notes=clinical_notes.strip() if clinical_notes else ""
            )

            # Create items
            for item in items:
                PrescriptionItem.objects.create(
                    prescription=prescription,
                    medication_name=item["medication_name"].strip(),
                    strength=item.get("strength", "").strip(),
                    dosage=item["dosage"].strip(),
                    route=item.get("route", "Oral").strip(),
                    frequency=item["frequency"].strip(),
                    duration=item["duration"].strip(),
                    quantity=item["quantity"].strip(),
                    instructions=item.get("instructions", "").strip()
                )

            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_CREATE",
                resource_type="Prescription",
                resource_id=str(prescription.id),
                actor_id=requesting_user_id,
                actor_username=c.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=c.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"prescription_number": prescription_number, "items_count": len(items)}
            )

            return PrescriptionService._serialize_prescription(prescription)

    @staticmethod
    def update_prescription_draft(
        prescription_id: int,
        clinical_notes: str,
        items: List[Dict[str, Any]],
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Updates an existing draft prescription and its line items.
        Modifications are strictly blocked once a prescription is ISSUED or CANCELLED.
        """
        from apps.core.models import Prescription, PrescriptionItem

        with transaction.atomic():
            p = Prescription.objects.select_for_update().filter(id=prescription_id).first()
            if not p:
                raise ValueError(f"Prescription with ID {prescription_id} not found.")

            if p.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: You are not the prescribing doctor for this prescription.")

            if p.status != "DRAFT":
                raise ValueError(f"Cannot modify prescription: current status is '{p.status}'. Issued prescriptions are immutable.")

            if not items:
                raise ValueError("Prescription must contain at least one medication item.")

            PrescriptionService._validate_items_payload(items)

            p.clinical_notes = clinical_notes.strip() if clinical_notes else ""
            p.save()

            # Delete old draft items and re-create updated items
            p.items.all().delete()
            for item in items:
                PrescriptionItem.objects.create(
                    prescription=p,
                    medication_name=item["medication_name"].strip(),
                    strength=item.get("strength", "").strip(),
                    dosage=item["dosage"].strip(),
                    route=item.get("route", "Oral").strip(),
                    frequency=item["frequency"].strip(),
                    duration=item["duration"].strip(),
                    quantity=item["quantity"].strip(),
                    instructions=item.get("instructions", "").strip()
                )

            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_UPDATE",
                resource_type="Prescription",
                resource_id=str(p.id),
                actor_id=requesting_user_id,
                actor_username=p.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"prescription_number": p.prescription_number, "items_count": len(items)}
            )

            return PrescriptionService._serialize_prescription(p)

    @staticmethod
    def issue_prescription(
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Formally issues an electronic prescription.
        Idempotent: if already ISSUED, returns existing issued record without error or duplicate document.
        Once issued, content is finalized and locked against modification.
        """
        from apps.core.models import Prescription

        with transaction.atomic():
            p = Prescription.objects.select_for_update().filter(id=prescription_id).first()
            if not p:
                raise ValueError(f"Prescription with ID {prescription_id} not found.")

            if p.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: You are not the prescribing doctor for this prescription.")

            if p.status == "ISSUED":
                # Idempotency: return already-issued prescription
                return PrescriptionService._serialize_prescription(p)

            if p.status == "CANCELLED":
                raise ValueError("Cannot issue a prescription that has been cancelled.")

            if not p.items.exists():
                raise ValueError("Cannot issue an empty prescription with no medication items.")

            # Duplicate Prevention: Ensure no other prescription is already active for this consultation
            other_active = Prescription.objects.filter(
                consultation=p.consultation, status="ISSUED"
            ).exclude(id=p.id).first()
            if other_active:
                raise ValueError(
                    f"Prescription #{other_active.prescription_number} is already active for this consultation encounter. "
                    "Duplicate issuance is prevented."
                )

            p.status = "ISSUED"
            p.issued_at = timezone.now()
            p.save()

            # Generate official ReportLab PDF document with SHA-256 integrity hash
            try:
                from shared.services.prescription_document_service import PrescriptionDocumentService
                PrescriptionDocumentService.generate_prescription_document(
                    prescription_id=p.id,
                    requesting_user_id=requesting_user_id,
                    user_roles=user_roles,
                    ip_address=ip_address
                )
            except Exception as e:
                logger.warning(f"Could not auto-generate PDF document for prescription #{p.id}: {e}")

            # Post-commit notification hook
            rx_id = p.id
            transaction.on_commit(lambda r=rx_id: NotificationService.notify_prescription_available(r))

            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_ISSUE",
                resource_type="Prescription",
                resource_id=str(p.id),
                actor_id=requesting_user_id,
                actor_username=p.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"prescription_number": p.prescription_number}
            )

            return PrescriptionService._serialize_prescription(p)

    @staticmethod
    def cancel_prescription(
        prescription_id: int,
        reason: str,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Cancels an issued or draft prescription with an audited cancellation reason.
        Preserves original issued information without deletion.
        """
        from apps.core.models import Prescription

        if not reason.strip():
            raise ValueError("A clear reason for prescription cancellation must be provided.")

        with transaction.atomic():
            p = Prescription.objects.select_for_update().filter(id=prescription_id).first()
            if not p:
                raise ValueError(f"Prescription with ID {prescription_id} not found.")

            if p.doctor.user_id != requesting_user_id:
                raise PermissionDenied("Access Denied: Only the prescribing doctor can cancel this prescription.")

            if p.status == "CANCELLED":
                raise ValueError("Prescription is already cancelled.")

            p.status = "CANCELLED"
            p.cancellation_reason = reason.strip()
            p.cancelled_at = timezone.now()
            p.cancelled_by_id = requesting_user_id
            p.save()

            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_CANCEL",
                resource_type="Prescription",
                resource_id=str(p.id),
                actor_id=requesting_user_id,
                actor_username=p.doctor.user.username,
                actor_role=RoleEnum.DOCTOR.value,
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="SUCCESS",
                metadata={"prescription_number": p.prescription_number, "reason": reason}
            )

            return PrescriptionService._serialize_prescription(p)

    @staticmethod
    def get_prescription(
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Retrieves prescription details with object-level authorization.
        Only the owning patient or the prescribing doctor is permitted.
        """
        from apps.core.models import Prescription

        p = (
            Prescription.objects.select_related("patient__user", "doctor__user", "doctor__department")
            .prefetch_related("items")
            .filter(id=prescription_id)
            .first()
        )
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        is_patient = p.patient.user_id == requesting_user_id
        is_doctor = p.doctor.user_id == requesting_user_id

        if not (is_patient or is_doctor):
            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_READ",
                resource_type="Prescription",
                resource_id=str(prescription_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the patient nor prescribing doctor"}
            )
            raise PermissionDenied("Access Denied: You do not have permission to view this prescription.")

        # Clinical Privacy: Draft prescriptions cannot be viewed by patients
        if is_patient and p.status == "DRAFT":
            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_READ",
                resource_type="Prescription",
                resource_id=str(prescription_id),
                actor_id=requesting_user_id,
                actor_role=RoleEnum.PATIENT.value,
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "Patient attempted to access draft prescription"}
            )
            raise PermissionDenied("Access Denied: Draft prescriptions cannot be viewed by patients.")

        ClinicalAuditService.log_clinical_event(
            action="PRESCRIPTION_READ",
            resource_type="Prescription",
            resource_id=str(prescription_id),
            actor_id=requesting_user_id,
            actor_role=RoleEnum.PATIENT.value if is_patient else RoleEnum.DOCTOR.value,
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS"
        )

        return PrescriptionService._serialize_prescription(p)

    @staticmethod
    def list_prescriptions(
        requesting_user_id: int,
        user_roles: List[str],
        patient_id: Optional[int] = None,
        doctor_id: Optional[int] = None,
        status: Optional[str] = None,
        page: Optional[int] = None,
        page_size: Optional[int] = None,
        ip_address: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Lists prescriptions scoped to the authenticated caller's permitted role.
        Patients only view their own; Doctors view prescriptions authored by them.
        """
        from apps.core.models import Prescription

        qs = (
            Prescription.objects.select_related("patient__user", "doctor__user")
            .prefetch_related("items")
            .order_by("-created_at")
        )

        if RoleEnum.PATIENT.value in user_roles:
            qs = qs.filter(patient__user_id=requesting_user_id).exclude(status="DRAFT")
        elif RoleEnum.DOCTOR.value in user_roles:
            qs = qs.filter(doctor__user_id=requesting_user_id)
            if patient_id:
                qs = qs.filter(patient_id=patient_id)
        else:
            raise PermissionDenied("Access Denied: Only patients and doctors can list clinical prescriptions.")

        if status:
            qs = qs.filter(status=status)

        if page is not None and page_size is not None:
            start = (page - 1) * page_size
            qs = qs[start : start + page_size]

        return [PrescriptionService._serialize_prescription(p) for p in qs]

    @staticmethod
    def _validate_items_payload(items: List[Dict[str, Any]]) -> None:
        """
        Validates that medication items have all required clinical fields.
        Enforces strict clinical safety:
        - If dosage is missing but strength is provided: rejects without assuming strength is dosage.
        - If dosage and strength are both missing: rejects with clear requirement.
        - Never silently defaults to generic fallbacks.
        """
        if not items:
            raise ValueError("Prescription must contain at least one medication item.")

        required_fields = ["medication_name", "dosage", "frequency", "duration", "quantity"]
        for idx, item in enumerate(items):
            med_name = item.get("medication_name", "").strip() if item.get("medication_name") else f"Item #{idx + 1}"
            dosage = item.get("dosage", "").strip() if item.get("dosage") else ""
            strength = item.get("strength", "").strip() if item.get("strength") else ""

            # Strict dosage validation: Never assume strength is dosage, never fallback to '1 dose'
            if not dosage:
                if strength:
                    raise ValueError(
                        f"Prescription item #{idx + 1} ('{med_name}') specifies strength '{strength}' but is missing prescribed dosage. "
                        f"Dosage cannot be assumed from strength alone; please enter the explicit dosage (e.g., '1 tablet', '10ml', '500mg')."
                    )
                else:
                    raise ValueError(
                        f"Prescription item #{idx + 1} ('{med_name}') is missing required field 'dosage' (missing prescribed dosage). "
                        f"Please enter the prescribed dosage (e.g., '1 tablet', '500mg')."
                    )

            for field in required_fields:
                val = item.get(field)
                if not val or not str(val).strip():
                    raise ValueError(f"Prescription item #{idx + 1} ('{med_name}') is missing required field '{field}'.")

    @staticmethod
    def _serialize_prescription(p) -> Dict[str, Any]:
        """Serializes a prescription record and its items."""
        items = [
            {
                "id": item.id,
                "medication_name": item.medication_name,
                "strength": item.strength,
                "dosage": item.dosage,
                "route": item.route,
                "frequency": item.frequency,
                "duration": item.duration,
                "quantity": item.quantity,
                "instructions": item.instructions,
            }
            for item in p.items.all()
        ]

        doc_info = None
        if hasattr(p, "document") and p.document:
            doc_info = {
                "document_uuid": str(p.document.document_uuid),
                "file_size_bytes": p.document.file_size_bytes,
                "generated_at": p.document.generated_at.isoformat(),
            }

        return {
            "id": p.id,
            "consultation_id": p.consultation_id,
            "patient_id": p.patient_id,
            "patient_name": p.patient.user.username,
            "doctor_id": p.doctor_id,
            "doctor_name": f"Dr. {p.doctor.user.username}",
            "prescription_number": p.prescription_number,
            "status": p.status,
            "clinical_notes": p.clinical_notes,
            "issued_at": p.issued_at.isoformat() if p.issued_at else None,
            "cancellation_reason": p.cancellation_reason,
            "cancelled_at": p.cancelled_at.isoformat() if p.cancelled_at else None,
            "created_at": p.created_at.isoformat(),
            "updated_at": p.updated_at.isoformat(),
            "items": items,
            "document": doc_info,
        }

