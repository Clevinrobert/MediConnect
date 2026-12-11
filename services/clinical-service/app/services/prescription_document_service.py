"""
Prescription Document Service
Generates production-grade ReportLab PDFs for issued prescriptions.
Provides SHA-256 cryptographic integrity verification, atomic file storage,
path traversal defense, and authorized streaming.
"""

import os
import uuid
import hashlib
from pathlib import Path, PureWindowsPath
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from reportlab.pdfgen import canvas

from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import RoleEnum
from app.models.prescription import Prescription, PrescriptionDocument, PrescriptionStatusEnum
from app.repositories.prescription_repository import PrescriptionRepository
from app.repositories.document_repository import DocumentRepository
from app.services.clinical_audit_service import ClinicalAuditService


class NumberedCanvas(canvas.Canvas):
    """
    Two-pass ReportLab canvas to draw running headers/footers with
    dynamic page numbers, prescription identifiers, and tamper-evident notice.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self.prescription_number = getattr(self, "prescription_number", "RX-UNKNOWN")
        self.document_uuid_str = getattr(self, "document_uuid_str", "")

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, total_pages: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748b"))

        # Footer divider line
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.5)
        self.line(36, 36, 595.27 - 36, 36)

        # Left footer: Rx and Document UUID
        footer_left = f"Rx Number: {self.prescription_number}  |  Doc UUID: {self.document_uuid_str}"
        self.drawString(36, 24, footer_left)

        # Right footer: Page X of Y
        page_str = f"Page {self._pageNumber} of {total_pages}"
        self.drawRightString(595.27 - 36, 24, page_str)

        # Disclaimer
        disclaimer = "Official MediConnect Digital Health Record — Tamper-Evident SHA-256 Protected"
        self.drawCentredString(595.27 / 2, 12, disclaimer)
        self.restoreState()


class PrescriptionDocumentService:
    """Dedicated service for electronic prescription PDF rendering and cryptographic verification."""

    @staticmethod
    def get_document_root() -> Path:
        """
        Resolves and returns the configured document storage root directory.
        Defaults to protected_documents/prescriptions relative to MediConnect root.
        """
        doc_root_env = os.getenv("MEDICONNECT_DOCUMENT_ROOT")
        if doc_root_env:
            root_path = Path(doc_root_env).resolve()
        else:
            # Anchor to MediConnect repository root
            root_path = Path(__file__).resolve().parent.parent.parent.parent.parent / "protected_documents" / "prescriptions"

        root_path.mkdir(parents=True, exist_ok=True)
        return root_path

    @classmethod
    def resolve_safe_path(cls, relative_path: str) -> Path:
        """
        Resolves a relative file path against the configured document root.
        Strictly prevents path traversal attacks, absolute paths, and drive anchors.
        """
        if not relative_path or not str(relative_path).strip():
            raise PermissionError("Access Denied: Path traversal detected.")

        raw_str = str(relative_path).strip()
        windows_path = PureWindowsPath(raw_str)
        if (
            raw_str.startswith(("/", "\\"))
            or Path(raw_str).is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
        ):
            raise PermissionError("Access Denied: Path traversal detected.")

        doc_root = cls.get_document_root()
        normalized_path = raw_str.replace("\\", "/")
        target_path = (doc_root / normalized_path).resolve()

        # Strict containment check
        try:
            target_path.relative_to(doc_root)
        except ValueError:
            raise PermissionError("Access Denied: Path traversal detected.")

        return target_path

    @classmethod
    def calculate_file_sha256(cls, file_path: Path) -> str:
        """Calculates SHA-256 checksum of a file on disk."""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(65536), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    @classmethod
    def generate_prescription_document(
        cls,
        db: Session,
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generates a ReportLab PDF document for an ISSUED prescription.
        Uses atomic file replacement, computes SHA-256 checksum, records file size, and logs audit.
        Idempotent: Reuses existing intact document if already generated.
        """
        p = PrescriptionRepository.get_by_id_for_update(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        # Authorization check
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

        is_doctor = (
            p.doctor_id == requesting_user_id
            or (doctor_user_id is not None and doctor_user_id == requesting_user_id)
            or (getattr(p, "doctor", None) and getattr(p.doctor, "user_id", None) == requesting_user_id)
        )
        is_patient = (
            (patient_user_id is not None and patient_user_id == requesting_user_id)
            or (getattr(p, "patient", None) and getattr(p.patient, "user_id", None) == requesting_user_id)
            or (patient_user_id is None and p.patient_id == requesting_user_id)
        )

        if not (is_doctor or is_patient):
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PRESCRIPTION_DOCUMENT_ACCESS_DENIED",
                resource_type="Prescription",
                resource_id=str(p.id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the prescribing doctor nor the owning patient"},
            )
            raise PermissionError("Access Denied: You are not authorized to generate documents for this prescription.")

        if p.status == PrescriptionStatusEnum.DRAFT.value:
            raise ValueError("Cannot generate PDF document for a draft prescription. Prescription must be issued first.")

        if p.status == PrescriptionStatusEnum.CANCELLED.value:
            raise ValueError("Cannot generate PDF document for a cancelled prescription.")

        # Check existing document record
        existing_doc = DocumentRepository.get_by_prescription_id(db, p.id)
        if existing_doc:
            try:
                resolved_path = cls.resolve_safe_path(existing_doc.file_path)
                if resolved_path.exists() and resolved_path.is_file():
                    current_hash = cls.calculate_file_sha256(resolved_path)
                    current_size = resolved_path.stat().st_size
                    if (
                        current_hash == existing_doc.file_checksum_sha256
                        and current_size == existing_doc.file_size_bytes
                    ):
                        return {
                            "document_uuid": str(existing_doc.document_uuid),
                            "file_path": existing_doc.file_path,
                            "file_checksum_sha256": existing_doc.file_checksum_sha256,
                            "file_size_bytes": existing_doc.file_size_bytes,
                            "generated_at": existing_doc.generated_at.isoformat() if existing_doc.generated_at else None,
                        }
            except Exception:
                pass

        # Generate new PDF document
        doc_uuid = uuid.uuid4()
        now = datetime.now(timezone.utc)
        year_month = now.strftime("%Y/%m")

        doc_root = cls.get_document_root()
        dest_dir = doc_root / year_month
        dest_dir.mkdir(parents=True, exist_ok=True)

        file_name = f"{doc_uuid}.pdf"
        relative_path = f"{year_month}/{file_name}"
        final_file_path = dest_dir / file_name

        # Temporary file for atomic write
        temp_file_path = dest_dir / f"{doc_uuid}.tmp.{uuid.uuid4().hex}"

        try:
            cls._render_prescription_pdf(p, temp_file_path, doc_uuid)

            # Checksum & size
            file_size = temp_file_path.stat().st_size
            sha256_checksum = cls.calculate_file_sha256(temp_file_path)

            # Atomic replace into final destination
            os.replace(temp_file_path, final_file_path)

        except Exception as exc:
            if temp_file_path.exists():
                try:
                    temp_file_path.unlink()
                except OSError:
                    pass
            raise RuntimeError(f"Failed to generate prescription PDF: {str(exc)}") from exc

        # Create or update document metadata record
        doc_record = DocumentRepository.create_or_update(
            db=db,
            prescription_id=p.id,
            document_uuid=str(doc_uuid),
            file_path=relative_path,
            file_checksum_sha256=sha256_checksum,
            file_size_bytes=file_size,
            generated_by_id=requesting_user_id,
        )

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_PDF_GENERATED",
            resource_type="PrescriptionDocument",
            resource_id=str(doc_record.id),
            actor_id=requesting_user_id,
            actor_role=user_roles[0] if user_roles else "",
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={
                "prescription_number": p.prescription_number,
                "document_uuid": str(doc_uuid),
                "file_size_bytes": file_size,
            },
        )

        return {
            "document_uuid": str(doc_record.document_uuid),
            "file_path": doc_record.file_path,
            "file_checksum_sha256": doc_record.file_checksum_sha256,
            "file_size_bytes": doc_record.file_size_bytes,
            "generated_at": doc_record.generated_at.isoformat() if doc_record.generated_at else None,
        }

    @classmethod
    def get_document_for_download(
        cls,
        db: Session,
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Authorizes, cryptographically verifies, and retrieves prescription PDF for download.
        Checks SHA-256 checksum and size before serving.
        """
        p = PrescriptionRepository.get_by_id(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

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
                action="PRESCRIPTION_DOCUMENT_ACCESS_DENIED",
                resource_type="Prescription",
                resource_id=str(prescription_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the patient nor the prescribing doctor"},
            )
            raise PermissionError("Access Denied: You do not have permission to download this prescription document.")

        if p.status == PrescriptionStatusEnum.DRAFT.value:
            raise PermissionError("Access Denied: Draft prescriptions cannot be downloaded.")

        if p.status == PrescriptionStatusEnum.CANCELLED.value:
            raise ValueError("Prescription has been cancelled and cannot be downloaded.")

        doc = DocumentRepository.get_by_prescription_id(db, p.id)
        if not doc:
            # Auto-generate on demand
            cls.generate_prescription_document(
                db=db,
                prescription_id=p.id,
                requesting_user_id=requesting_user_id,
                user_roles=user_roles,
                ip_address=ip_address,
            )
            doc = DocumentRepository.get_by_prescription_id(db, p.id)

        file_path = cls.resolve_safe_path(doc.file_path)

        if not file_path.exists() or not file_path.is_file():
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
                resource_type="PrescriptionDocument",
                resource_id=str(doc.id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="FAILED",
                metadata={"reason": "Physical document file missing on disk"},
            )
            raise FileNotFoundError("Prescription document file is unavailable.")

        # Cryptographic SHA-256 and size verification
        current_checksum = cls.calculate_file_sha256(file_path)
        current_size = file_path.stat().st_size

        if current_checksum != doc.file_checksum_sha256 or current_size != doc.file_size_bytes:
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
                resource_type="PrescriptionDocument",
                resource_id=str(doc.id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="FAILED",
                metadata={"reason": "SHA-256 checksum or size mismatch"},
            )
            raise PermissionError("Document integrity verification failed. Document has been modified or corrupted.")

        ClinicalAuditService.log_clinical_event(
            db=db,
            action="PRESCRIPTION_DOCUMENT_DOWNLOADED",
            resource_type="PrescriptionDocument",
            resource_id=str(doc.id),
            actor_id=requesting_user_id,
            actor_role=user_roles[0] if user_roles else "",
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"prescription_number": p.prescription_number, "document_uuid": str(doc.document_uuid)},
        )

        safe_filename = f"Prescription_{p.prescription_number}.pdf"
        return {
            "file_path": file_path,
            "filename": safe_filename,
            "content_type": "application/pdf",
            "file_size": current_size,
            "document_uuid": str(doc.document_uuid),
            "checksum_sha256": current_checksum,
        }

    @classmethod
    def verify_prescription_document(
        cls,
        db: Session,
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Cryptographically verifies stored PDF on disk against registered SHA-256."""
        p = PrescriptionRepository.get_by_id(db, prescription_id)
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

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
        is_admin = RoleEnum.ADMIN.value in {r.upper() for r in user_roles}

        if not (is_patient or is_doctor or is_admin):
            raise PermissionError("Access Denied: You do not have permission to verify this document.")

        doc = DocumentRepository.get_by_prescription_id(db, p.id)
        if not doc:
            raise ValueError("Prescription does not have a generated document.")

        file_path = cls.resolve_safe_path(doc.file_path)
        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError("Prescription document file is unavailable on disk.")

        current_checksum = cls.calculate_file_sha256(file_path)
        current_size = file_path.stat().st_size
        is_valid = (current_checksum == doc.file_checksum_sha256 and current_size == doc.file_size_bytes)

        if not is_valid:
            ClinicalAuditService.log_clinical_event(
                db=db,
                action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
                resource_type="PrescriptionDocument",
                resource_id=str(doc.id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="TAMPERED",
                metadata={"reason": "Cryptographic SHA-256 or size mismatch"},
            )
            return {
                "valid": False,
                "document_uuid": str(doc.document_uuid),
                "checksum_sha256": current_checksum,
                "file_size_bytes": current_size,
                "message": "Cryptographic checksum mismatch. Document has been modified or corrupted.",
            }

        return {
            "valid": True,
            "document_uuid": str(doc.document_uuid),
            "checksum_sha256": current_checksum,
            "file_size_bytes": current_size,
            "message": "Cryptographic SHA-256 checksum and size match exactly. Document is authentic.",
        }

    @classmethod
    def _render_prescription_pdf(cls, prescription: Prescription, output_path: Path, doc_uuid: uuid.UUID) -> None:
        """Renders professional A4 prescription PDF using ReportLab."""
        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=A4,
            leftMargin=36,
            rightMargin=36,
            topMargin=40,
            bottomMargin=50,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "DocTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            textColor=colors.HexColor("#0f172a"),
        )
        subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#64748b"),
        )
        h2_style = ParagraphStyle(
            "H2Style",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#1e293b"),
        )
        body_style = ParagraphStyle(
            "Body",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#334155"),
        )
        header_cell_style = ParagraphStyle(
            "TH",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=11,
            textColor=colors.HexColor("#ffffff"),
        )

        story = []

        # Hospital Header
        story.append(Paragraph("MEDICONNECT HEALTHCARE PLATFORM", title_style))
        story.append(Paragraph("Official Electronic Medical Prescription", subtitle_style))
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0284c7"), spaceAfter=12))

        # Metadata grid: Doctor and Patient info
        doc_user = prescription.doctor.user.username if getattr(prescription, "doctor", None) and getattr(prescription.doctor, "user", None) else f"Doctor #{prescription.doctor_id}"
        patient_user = prescription.patient.user.username if getattr(prescription, "patient", None) and getattr(prescription.patient, "user", None) else f"Patient #{prescription.patient_id}"
        issued_date_str = prescription.issued_at.strftime("%Y-%m-%d %H:%M UTC") if prescription.issued_at else "DRAFT"

        info_data = [
            [
                Paragraph(f"<b>Prescribing Doctor:</b> Dr. {doc_user}", body_style),
                Paragraph(f"<b>Prescription No:</b> {prescription.prescription_number}", body_style),
            ],
            [
                Paragraph(f"<b>Patient Name:</b> {patient_user}", body_style),
                Paragraph(f"<b>Issued Date:</b> {issued_date_str}", body_style),
            ],
            [
                Paragraph(f"<b>Encounter ID:</b> #{prescription.consultation_id}", body_style),
                Paragraph(f"<b>Status:</b> {prescription.status}", body_style),
            ],
        ]
        info_table = Table(info_data, colWidths=[260, 260])
        info_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(info_table)
        story.append(Spacer(1, 15))

        # Medications Section
        story.append(Paragraph("PRESCRIBED MEDICATIONS", h2_style))
        story.append(Spacer(1, 6))

        med_headers = [
            Paragraph("Medication", header_cell_style),
            Paragraph("Dosage / Route", header_cell_style),
            Paragraph("Frequency", header_cell_style),
            Paragraph("Duration", header_cell_style),
            Paragraph("Qty", header_cell_style),
        ]
        med_rows = [med_headers]

        for item in prescription.items:
            med_desc = f"<b>{item.medication_name}</b>"
            if item.strength:
                med_desc += f" ({item.strength})"
            if item.instructions:
                med_desc += f"<br/><font color='#64748b' size=7>{item.instructions}</font>"

            med_rows.append([
                Paragraph(med_desc, body_style),
                Paragraph(f"{item.dosage}<br/>{item.route}", body_style),
                Paragraph(item.frequency, body_style),
                Paragraph(item.duration, body_style),
                Paragraph(item.quantity, body_style),
            ])

        med_table = Table(med_rows, colWidths=[180, 95, 95, 95, 55])
        med_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284c7")),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#ffffff"), colors.HexColor("#f8fafc")]),
        ]))
        story.append(med_table)
        story.append(Spacer(1, 15))

        # Clinical Notes if any
        if prescription.clinical_notes:
            story.append(Paragraph("CLINICAL INSTRUCTIONS & NOTES", h2_style))
            story.append(Spacer(1, 4))
            story.append(Paragraph(prescription.clinical_notes, body_style))
            story.append(Spacer(1, 15))

        # Build document with custom canvas
        def make_canvas(*args, **kwargs):
            c = NumberedCanvas(*args, **kwargs)
            c.prescription_number = prescription.prescription_number
            c.document_uuid_str = str(doc_uuid)
            return c

        doc.build(story, canvasmaker=make_canvas)
