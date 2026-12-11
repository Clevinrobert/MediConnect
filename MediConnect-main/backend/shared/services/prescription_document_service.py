"""
Prescription Document Service
Shared business logic for digital prescription PDF generation, SHA-256 integrity verification,
atomic filesystem storage, and authorized document streaming.
"""

import os
import uuid
import hashlib
from pathlib import Path
from datetime import datetime, date
from typing import Optional, Dict, Any, Tuple, List

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import PermissionDenied, ObjectDoesNotExist

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
    HRFlowable,
)
from reportlab.pdfgen import canvas

from shared.permissions.rbac import RoleEnum
from shared.services.clinical_audit_service import ClinicalAuditService


class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to calculate the exact total page count and draw
    professional running footers with page numbers, document UUID, and Rx identifier.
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
    """Dedicated service for electronic prescription PDF creation and integrity verification."""

    @staticmethod
    def get_document_root() -> Path:
        """Resolves and returns the configured protected document storage root."""
        root_path = getattr(
            settings,
            "MEDICONNECT_DOCUMENT_ROOT",
            settings.PROJECT_ROOT / "protected_documents" / "prescriptions"
        )
        resolved = Path(root_path).resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        return resolved

    @classmethod
    def resolve_safe_path(cls, relative_path: str) -> Path:
        """
        Resolves a relative file path against the configured document root.
        Strictly prevents path traversal attacks and absolute path overrides.
        """
        if not relative_path or not str(relative_path).strip():
            raise PermissionDenied("Access Denied: Path traversal detected.")

        raw_str = str(relative_path).strip()
        # Normalize Windows separators too, even when running on POSIX. This
        # keeps stored paths portable and prevents backslash traversal bypasses.
        normalized_path = raw_str.replace("\\", "/")
        # Reject absolute paths, root-relative paths, or windows drive anchors
        if (
            normalized_path.startswith("/")
            or Path(normalized_path).is_absolute()
            or (len(normalized_path) >= 3 and normalized_path[1] == ":" and normalized_path[2] == "/")
        ):
            raise PermissionDenied("Access Denied: Path traversal detected.")

        doc_root = cls.get_document_root()
        target_path = (doc_root / normalized_path).resolve()

        # Strict containment check
        try:
            target_path.relative_to(doc_root)
        except ValueError:
            raise PermissionDenied("Access Denied: Path traversal detected.")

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
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generates a production-grade PDF document for an ISSUED prescription.
        Verifies authorization, validates prescription status, ensures atomic file writes,
        calculates SHA-256 hash, and records clinical audit trails.
        Idempotent: Reuses existing valid document if already generated and uncorrupted.
        """
        from apps.core.models import Prescription, PrescriptionDocument

        with transaction.atomic():
            # Lock prescription row to prevent concurrent duplicate generation
            p = (
                Prescription.objects.select_for_update()
                .select_related(
                    "doctor__user",
                    "doctor__department",
                    "patient__user",
                    "consultation__appointment"
                )
                .prefetch_related("items")
                .filter(id=prescription_id)
                .first()
            )

            if not p:
                raise ValueError(f"Prescription with ID {prescription_id} not found.")

            # Authorization Check
            is_doctor = p.doctor.user_id == requesting_user_id
            is_patient = p.patient.user_id == requesting_user_id
            is_admin = RoleEnum.ADMIN.value in user_roles

            # Doctor can generate for their prescription; Patient can trigger generation for their issued Rx
            if not (is_doctor or is_patient):
                ClinicalAuditService.log_clinical_event(
                    action="PRESCRIPTION_DOCUMENT_ACCESS_DENIED",
                    resource_type="Prescription",
                    resource_id=str(p.id),
                    actor_id=requesting_user_id,
                    actor_role=user_roles[0] if user_roles else "UNKNOWN",
                    patient_id=p.patient_id,
                    ip_address=ip_address,
                    outcome="DENIED",
                    metadata={"reason": "User is neither the prescribing doctor nor the owning patient"}
                )
                raise PermissionDenied("Access Denied: You are not authorized to generate documents for this prescription.")

            # Prescription Status Validation
            if p.status == "DRAFT":
                raise ValueError("Cannot generate PDF document for a draft prescription. Prescription must be issued first.")

            if p.status == "CANCELLED":
                raise ValueError("Cannot generate PDF document for a cancelled prescription.")

            if p.status != "ISSUED":
                raise ValueError(f"Prescription has invalid status '{p.status}' for document generation.")

            # Check if document already exists
            existing_doc = PrescriptionDocument.objects.filter(prescription=p).first()
            if existing_doc:
                # Verify existing document integrity on disk
                try:
                    resolved_path = cls.resolve_safe_path(existing_doc.file_path)
                    if resolved_path.exists() and resolved_path.is_file():
                        current_hash = cls.calculate_file_sha256(resolved_path)
                        current_size = resolved_path.stat().st_size
                        if (
                            current_hash == existing_doc.file_checksum_sha256
                            and current_size == existing_doc.file_size_bytes
                        ):
                            # Existing document is intact and valid; reuse it!
                            return cls._serialize_document(existing_doc)
                except Exception:
                    pass

                # If existing document record points to corrupted or missing file on disk:
                ClinicalAuditService.log_clinical_event(
                    action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
                    resource_type="PrescriptionDocument",
                    resource_id=str(existing_doc.id),
                    actor_id=requesting_user_id,
                    actor_role=user_roles[0] if user_roles else "",
                    patient_id=p.patient_id,
                    ip_address=ip_address,
                    outcome="FAILED",
                    metadata={"reason": "Existing file missing or checksum mismatch; regenerating under lock."}
                )

            # Generate new PDF document
            doc_uuid = uuid.uuid4()
            now = timezone.now()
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

                # Calculate SHA-256 and size from exact written file
                file_size = temp_file_path.stat().st_size
                sha256_checksum = cls.calculate_file_sha256(temp_file_path)

                # Atomic replace into final destination
                os.replace(temp_file_path, final_file_path)

                # Set secure read permissions (read-only for owner/group where supported)
                try:
                    os.chmod(final_file_path, 0o600)
                except OSError:
                    pass

            except Exception as exc:
                if temp_file_path.exists():
                    try:
                        temp_file_path.unlink()
                    except OSError:
                        pass
                ClinicalAuditService.log_clinical_event(
                    action="PRESCRIPTION_DOCUMENT_GENERATION_FAILED",
                    resource_type="Prescription",
                    resource_id=str(p.id),
                    actor_id=requesting_user_id,
                    actor_role=user_roles[0] if user_roles else "",
                    patient_id=p.patient_id,
                    ip_address=ip_address,
                    outcome="FAILED",
                    metadata={"error": str(exc)[:200]}
                )
                raise RuntimeError(f"Failed to generate prescription PDF: {str(exc)}") from exc

            # Update or create document record
            if existing_doc:
                existing_doc.document_uuid = doc_uuid
                existing_doc.file_path = relative_path
                existing_doc.file_checksum_sha256 = sha256_checksum
                existing_doc.file_size_bytes = file_size
                existing_doc.generated_by_id = requesting_user_id
                existing_doc.save()
                doc_record = existing_doc
            else:
                doc_record = PrescriptionDocument.objects.create(
                    prescription=p,
                    document_uuid=doc_uuid,
                    file_path=relative_path,
                    file_checksum_sha256=sha256_checksum,
                    file_size_bytes=file_size,
                    generated_by_id=requesting_user_id,
                )

            # Audit success
            ClinicalAuditService.log_clinical_event(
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
                }
            )

            return cls._serialize_document(doc_record)

    @classmethod
    def get_document_for_download(
        cls,
        prescription_id: int,
        requesting_user_id: int,
        user_roles: List[str],
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Authorizes, retrieves, and cryptographically validates a prescription PDF for download.
        Verifies SHA-256 and exact file size before returning the file path.
        """
        from apps.core.models import Prescription, PrescriptionDocument

        p = (
            Prescription.objects.select_related("doctor__user", "patient__user")
            .filter(id=prescription_id)
            .first()
        )
        if not p:
            raise ValueError(f"Prescription with ID {prescription_id} not found.")

        # Role & Ownership checks
        is_patient = p.patient.user_id == requesting_user_id
        is_doctor = p.doctor.user_id == requesting_user_id

        if not (is_patient or is_doctor):
            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_DOCUMENT_ACCESS_DENIED",
                resource_type="Prescription",
                resource_id=str(prescription_id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "UNKNOWN",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="DENIED",
                metadata={"reason": "User is neither the patient nor the prescribing doctor"}
            )
            raise PermissionDenied("Access Denied: You do not have permission to download this prescription document.")

        if p.status == "DRAFT":
            raise PermissionDenied("Access Denied: Draft prescriptions cannot be downloaded.")

        if p.status == "CANCELLED":
            raise ValueError("Prescription has been cancelled and cannot be downloaded.")

        # Retrieve or auto-generate document if missing
        doc = PrescriptionDocument.objects.filter(prescription=p).first()
        if not doc:
            # Generate on demand for authorized party
            cls.generate_prescription_document(
                prescription_id=p.id,
                requesting_user_id=requesting_user_id,
                user_roles=user_roles,
                ip_address=ip_address
            )
            doc = PrescriptionDocument.objects.filter(prescription=p).first()

        # Resolve path safely
        file_path = cls.resolve_safe_path(doc.file_path)

        # Resilient recovery: If physical file is missing from disk (e.g. ephemeral container restart),
        # regenerate the tamper-evident PDF on-demand for authorized caller
        if not file_path.exists() or not file_path.is_file():
            cls.generate_prescription_document(
                prescription_id=p.id,
                requesting_user_id=requesting_user_id,
                user_roles=user_roles,
                ip_address=ip_address
            )
            doc.refresh_from_db()
            file_path = cls.resolve_safe_path(doc.file_path)

        if not file_path.exists() or not file_path.is_file():
            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
                resource_type="PrescriptionDocument",
                resource_id=str(doc.id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="FAILED",
                metadata={"reason": "Physical document file missing on disk"}
            )
            raise FileNotFoundError("Prescription document file is unavailable.")

        # Verify SHA-256 Checksum and size
        current_checksum = cls.calculate_file_sha256(file_path)
        current_size = file_path.stat().st_size

        if current_checksum != doc.file_checksum_sha256 or current_size != doc.file_size_bytes:
            ClinicalAuditService.log_clinical_event(
                action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
                resource_type="PrescriptionDocument",
                resource_id=str(doc.id),
                actor_id=requesting_user_id,
                actor_role=user_roles[0] if user_roles else "",
                patient_id=p.patient_id,
                ip_address=ip_address,
                outcome="FAILED",
                metadata={"reason": "SHA-256 checksum or size mismatch"}
            )
            raise PermissionDenied("Document integrity verification failed. Document has been modified or corrupted.")

        # Audit successful download
        ClinicalAuditService.log_clinical_event(
            action="PRESCRIPTION_DOCUMENT_DOWNLOADED",
            resource_type="PrescriptionDocument",
            resource_id=str(doc.id),
            actor_id=requesting_user_id,
            actor_role=user_roles[0] if user_roles else "",
            patient_id=p.patient_id,
            ip_address=ip_address,
            outcome="SUCCESS",
            metadata={"prescription_number": p.prescription_number, "document_uuid": str(doc.document_uuid)}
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
    def _render_prescription_pdf(cls, prescription, output_file_path: Path, doc_uuid: uuid.UUID) -> None:
        """
        Renders an A4 prescription PDF using ReportLab with table formatting,
        text auto-wrapping, and running headers/footers.
        """
        doc = SimpleDocTemplate(
            str(output_file_path),
            pagesize=A4,
            leftMargin=36,
            rightMargin=36,
            topMargin=36,
            bottomMargin=45
        )

        styles = getSampleStyleSheet()

        # Custom typography styles
        hospital_title_style = ParagraphStyle(
            "HospitalTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.HexColor("#0f172a"),
            alignment=0,
        )

        hospital_sub_style = ParagraphStyle(
            "HospitalSub",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#475569"),
            alignment=0,
        )

        banner_title_style = ParagraphStyle(
            "BannerTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=14,
            textColor=colors.HexColor("#1e3a8a"),
            alignment=2,
        )

        banner_sub_style = ParagraphStyle(
            "BannerSub",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#059669"),
            alignment=2,
        )

        meta_label_style = ParagraphStyle(
            "MetaLabel",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#64748b"),
        )

        meta_val_style = ParagraphStyle(
            "MetaValue",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#0f172a"),
        )

        table_header_style = ParagraphStyle(
            "TableHeader",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#1e293b"),
        )

        item_cell_bold = ParagraphStyle(
            "ItemBold",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#0f172a"),
        )

        item_cell_regular = ParagraphStyle(
            "ItemRegular",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#334155"),
        )

        instructions_style = ParagraphStyle(
            "Instructions",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#475569"),
        )

        elements = []

        # Hospital Identity Config
        hosp_name = getattr(settings, "HOSPITAL_NAME", "MediConnect General Hospital")
        hosp_addr = getattr(settings, "HOSPITAL_ADDRESS", "100 Healthcare Boulevard, Suite 400, Metro City, MC 90210")
        hosp_contact = f"Phone: {getattr(settings, 'HOSPITAL_PHONE', '+1 (800) 555-MEDI')}  |  Email: {getattr(settings, 'HOSPITAL_EMAIL', 'prescriptions@mediconnect.health')}"

        # Top Header Banner Table
        header_data = [
            [
                Paragraph(f"<b>{hosp_name}</b>", hospital_title_style),
                Paragraph("OFFICIAL MEDICAL PRESCRIPTION", banner_title_style),
            ],
            [
                Paragraph(f"{hosp_addr}<br/>{hosp_contact}", hospital_sub_style),
                Paragraph(f"Rx #{prescription.prescription_number}<br/>STATUS: {prescription.status}", banner_sub_style),
            ]
        ]
        header_table = Table(header_data, colWidths=[310, 213])
        header_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        elements.append(header_table)
        elements.append(Spacer(1, 8))
        elements.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1e3a8a"), spaceAfter=10))

        # Doctor, Patient, and Encounter Details
        patient = prescription.patient
        patient_user = patient.user
        doctor = prescription.doctor
        doctor_user = doctor.user
        consultation = prescription.consultation
        appointment = consultation.appointment if consultation else None

        # Patient demographics
        patient_full_name = getattr(patient_user, "username", "Verified Patient")
        pat_dob_str = str(patient.date_of_birth) if patient.date_of_birth else "N/A"
        pat_gender_str = patient.gender or "N/A"
        pat_contact_str = patient.emergency_contact_phone or getattr(patient_user, "email", "N/A") or "N/A"

        # Doctor details
        doc_full_name = f"Dr. {getattr(doctor_user, 'username', 'Attending Physician')}"
        doc_dept = doctor.department.name if doctor.department else "General Medicine"
        doc_license = doctor.license_number or "LIC-VERIFIED"

        issued_datetime_str = prescription.issued_at.strftime("%Y-%m-%d %H:%M UTC") if prescription.issued_at else timezone.now().strftime("%Y-%m-%d %H:%M UTC")
        apt_ref = f"Apt #{appointment.id} ({appointment.appointment_date})" if appointment else f"Consultation #{consultation.id}"

        metadata_data = [
            [
                Paragraph("<b>PATIENT INFORMATION</b>", meta_label_style),
                Paragraph("<b>PRESCRIBING PHYSICIAN</b>", meta_label_style),
                Paragraph("<b>DISPENSING METADATA</b>", meta_label_style),
            ],
            [
                Paragraph(f"<b>Name:</b> {patient_full_name}", meta_val_style),
                Paragraph(f"<b>Physician:</b> {doc_full_name}", meta_val_style),
                Paragraph(f"<b>Rx Number:</b> {prescription.prescription_number}", meta_val_style),
            ],
            [
                Paragraph(f"<b>DOB:</b> {pat_dob_str} | <b>Gender:</b> {pat_gender_str}", meta_val_style),
                Paragraph(f"<b>Department:</b> {doc_dept}", meta_val_style),
                Paragraph(f"<b>Issue Date:</b> {issued_datetime_str}", meta_val_style),
            ],
            [
                Paragraph(f"<b>Emergency Contact:</b> {pat_contact_str}", meta_val_style),
                Paragraph(f"<b>Medical License:</b> {doc_license}", meta_val_style),
                Paragraph(f"<b>Encounter Ref:</b> {apt_ref}", meta_val_style),
            ],
        ]

        meta_table = Table(metadata_data, colWidths=[175, 175, 173])
        meta_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]))
        elements.append(meta_table)
        elements.append(Spacer(1, 14))

        # Rx Section Title
        rx_title_style = ParagraphStyle(
            "RxSectionTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#0f172a"),
        )
        elements.append(Paragraph("<b>℞ PRESCRIBED MEDICATIONS &amp; DOSING SCHEDULE</b>", rx_title_style))
        elements.append(Spacer(1, 6))

        # Medication Table
        # Printable width: 595.27 - 72 = 523.27 pt
        col_widths = [115, 45, 45, 40, 60, 45, 38, 135]
        item_headers = [
            Paragraph("Medication", table_header_style),
            Paragraph("Strength", table_header_style),
            Paragraph("Dosage", table_header_style),
            Paragraph("Route", table_header_style),
            Paragraph("Frequency", table_header_style),
            Paragraph("Duration", table_header_style),
            Paragraph("Qty", table_header_style),
            Paragraph("Patient Instructions", table_header_style),
        ]

        items_table_data = [item_headers]

        for item in prescription.items.all():
            items_table_data.append([
                Paragraph(item.medication_name, item_cell_bold),
                Paragraph(item.strength or "-", item_cell_regular),
                Paragraph(item.dosage, item_cell_regular),
                Paragraph(item.route, item_cell_regular),
                Paragraph(item.frequency, item_cell_regular),
                Paragraph(item.duration, item_cell_regular),
                Paragraph(item.quantity, item_cell_regular),
                Paragraph(item.instructions or "-", instructions_style),
            ])

        items_table = Table(items_table_data, colWidths=col_widths, repeatRows=1)
        items_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(items_table)
        elements.append(Spacer(1, 14))

        # Clinical Notes / Physician Instructions (if present)
        if prescription.clinical_notes:
            notes_header = Paragraph("<b>PHYSICIAN CLINICAL INSTRUCTIONS &amp; WARNINGS:</b>", meta_label_style)
            notes_body = Paragraph(prescription.clinical_notes, instructions_style)
            notes_table = Table([[notes_header], [notes_body]], colWidths=[523])
            notes_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fffbeb")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#fde68a")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            elements.append(notes_table)
            elements.append(Spacer(1, 14))

        # Physician Signature Block & Security Validation
        sig_data = [
            [
                Paragraph("<b>DISPENSING VERIFICATION &amp; SECURITY</b><br/>"
                          "This document was digitally authorized by the attending physician via "
                          "MediConnect Role-Based Electronic Health Record System.<br/>"
                          f"SHA-256 integrity hash is recorded upon document creation.<br/>"
                          "Valid only when presented with corresponding patient identification.", instructions_style),
                Paragraph(f"<b>Electronically Signed By:</b><br/>"
                          f"{doc_full_name}, {doc_dept}<br/>"
                          f"License: {doc_license}<br/>"
                          f"Issued: {issued_datetime_str}", meta_val_style),
            ]
        ]
        sig_table = Table(sig_data, colWidths=[310, 213])
        sig_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        elements.append(KeepTogether(sig_table))

        # Build document with custom canvas
        def make_canvas(*args, **kwargs):
            c = NumberedCanvas(*args, **kwargs)
            c.prescription_number = prescription.prescription_number
            c.document_uuid_str = str(doc_uuid)
            return c

        doc.build(elements, canvasmaker=make_canvas)

    @classmethod
    def _serialize_document(cls, doc) -> Dict[str, Any]:
        """Serializes a PrescriptionDocument model instance."""
        return {
            "id": doc.id,
            "prescription_id": doc.prescription_id,
            "document_uuid": str(doc.document_uuid),
            "file_path": doc.file_path,
            "file_checksum_sha256": doc.file_checksum_sha256,
            "file_size_bytes": doc.file_size_bytes,
            "generated_at": doc.generated_at.isoformat() if doc.generated_at else None,
            "generated_by_id": doc.generated_by_id,
        }
