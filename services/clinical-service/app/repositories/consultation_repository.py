"""
Consultation Repository
Encapsulates database queries and transactions for consultations and amendments.
"""

from datetime import datetime, timezone
from typing import Optional, List, Tuple
from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from app.models.consultation import Consultation, ConsultationAmendment, ConsultationStatusEnum


class ConsultationRepository:
    """Database repository for Consultation and ConsultationAmendment models."""

    @staticmethod
    def get_by_id(db: Session, consultation_id: int) -> Optional[Consultation]:
        """Fetches consultation by ID with intra-service relationships."""
        stmt = (
            select(Consultation)
            .options(
                selectinload(Consultation.amendments),
                selectinload(Consultation.prescriptions),
            )
            .where(Consultation.id == consultation_id)
        )
        return db.scalars(stmt).unique().first()

    @staticmethod
    def get_by_id_for_update(db: Session, consultation_id: int) -> Optional[Consultation]:
        """Fetches consultation by ID with row-level lock (FOR UPDATE)."""
        stmt = (
            select(Consultation)
            .options(
                selectinload(Consultation.amendments),
                selectinload(Consultation.prescriptions),
            )
            .where(Consultation.id == consultation_id)
            .with_for_update()
        )
        return db.scalars(stmt).unique().first()

    @staticmethod
    def get_by_appointment_id(db: Session, appointment_id: int) -> Optional[Consultation]:
        """Fetches consultation by 1:1 appointment ID."""
        stmt = (
            select(Consultation)
            .options(
                selectinload(Consultation.amendments),
                selectinload(Consultation.prescriptions),
            )
            .where(Consultation.appointment_id == appointment_id)
        )
        return db.scalars(stmt).unique().first()

    @staticmethod
    def create(
        db: Session,
        appointment_id: int,
        patient_id: int,
        doctor_id: int,
        chief_complaint: str = "",
        status: str = ConsultationStatusEnum.IN_PROGRESS.value,
    ) -> Consultation:
        """Creates a new clinical consultation record."""
        consultation = Consultation(
            appointment_id=appointment_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            status=status,
            chief_complaint=chief_complaint,
        )
        db.add(consultation)
        db.flush()
        db.refresh(consultation)
        return consultation

    @staticmethod
    def update_draft(
        db: Session,
        consultation: Consultation,
        chief_complaint: str,
        examination_notes: str,
        diagnosis: str,
        treatment_plan: str,
    ) -> Consultation:
        """Updates draft consultation notes and clinical findings."""
        consultation.chief_complaint = chief_complaint.strip()
        consultation.examination_notes = examination_notes.strip()
        consultation.diagnosis = diagnosis.strip()
        consultation.treatment_plan = treatment_plan.strip()
        db.flush()
        db.refresh(consultation)
        return consultation

    @staticmethod
    def complete(db: Session, consultation: Consultation) -> Consultation:
        """Marks consultation as completed and records completion timestamp."""
        consultation.status = ConsultationStatusEnum.COMPLETED.value
        consultation.completed_at = datetime.now(timezone.utc)
        db.flush()
        db.refresh(consultation)
        return consultation

    @staticmethod
    def create_amendment(
        db: Session,
        consultation_id: int,
        amended_by_id: int,
        amendment_note: str,
        reason: str,
    ) -> ConsultationAmendment:
        """Appends an immutable clinical amendment to a completed consultation."""
        amendment = ConsultationAmendment(
            consultation_id=consultation_id,
            amended_by_id=amended_by_id,
            amendment_notes=amendment_note.strip(),
            reason=reason.strip(),
        )
        db.add(amendment)
        db.flush()
        db.refresh(amendment)
        return amendment

    @staticmethod
    def list_amendments(db: Session, consultation_id: int) -> List[ConsultationAmendment]:
        """Lists amendments for a consultation ordered chronologically."""
        stmt = (
            select(ConsultationAmendment)
            .where(ConsultationAmendment.consultation_id == consultation_id)
            .order_by(ConsultationAmendment.created_at.asc())
        )
        return list(db.scalars(stmt).unique().all())

    @staticmethod
    def list_patient_consultations(
        db: Session,
        patient_id: int,
        status: Optional[str] = "COMPLETED",
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[int, List[Consultation]]:
        """Retrieves paginated completed consultations for a patient."""
        base_stmt = select(Consultation).where(Consultation.patient_id == patient_id)
        if status:
            base_stmt = base_stmt.where(Consultation.status == status)

        # Count total
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        total = db.scalar(count_stmt) or 0

        # Paged query
        offset = (page - 1) * page_size
        stmt = (
            base_stmt
            .options(
                selectinload(Consultation.amendments),
                selectinload(Consultation.prescriptions),
            )
            .order_by(Consultation.started_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).unique().all())
        return total, items

