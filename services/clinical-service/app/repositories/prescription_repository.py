"""
Prescription Repository
Encapsulates database operations for electronic prescriptions and prescription items.
"""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy import select, func
from sqlalchemy.orm import Session, joinedload, selectinload
from app.models.prescription import (
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
    PrescriptionStatusEnum,
)


class PrescriptionRepository:
    """Database repository for Prescription and PrescriptionItem models."""

    @staticmethod
    def get_by_id(db: Session, prescription_id: int) -> Optional[Prescription]:
        """Fetches prescription by ID with patient, doctor, and line items."""
        stmt = (
            select(Prescription)
            .options(
                selectinload(Prescription.items),
                joinedload(Prescription.document),
            )
            .where(Prescription.id == prescription_id)
        )
        return db.scalars(stmt).unique().first()

    @staticmethod
    def get_by_id_for_update(db: Session, prescription_id: int) -> Optional[Prescription]:
        """Fetches prescription by ID with row-level lock (FOR UPDATE)."""
        stmt = (
            select(Prescription)
            .options(
                selectinload(Prescription.items),
                joinedload(Prescription.document),
            )
            .where(Prescription.id == prescription_id)
            .with_for_update()
        )
        return db.scalars(stmt).unique().first()

    @staticmethod
    def get_by_number(db: Session, prescription_number: str) -> Optional[Prescription]:
        """Fetches prescription by unique Rx number."""
        stmt = (
            select(Prescription)
            .options(
                selectinload(Prescription.items),
                joinedload(Prescription.document),
            )
            .where(Prescription.prescription_number == prescription_number)
        )
        return db.scalars(stmt).unique().first()

    @staticmethod
    def create(
        db: Session,
        consultation_id: int,
        patient_id: int,
        doctor_id: int,
        prescription_number: str,
        clinical_notes: str = "",
        status: str = PrescriptionStatusEnum.DRAFT.value,
    ) -> Prescription:
        """Creates a new prescription record."""
        rx = Prescription(
            consultation_id=consultation_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            prescription_number=prescription_number,
            status=status,
            clinical_notes=clinical_notes.strip(),
        )
        db.add(rx)
        db.flush()
        db.refresh(rx)
        return rx

    @staticmethod
    def add_items(db: Session, prescription_id: int, items_data: List[Dict[str, Any]]) -> List[PrescriptionItem]:
        """Adds medication items to a prescription."""
        created_items = []
        for item in items_data:
            pi = PrescriptionItem(
                prescription_id=prescription_id,
                medication_name=item["medication_name"].strip(),
                strength=item.get("strength", "").strip(),
                dosage=item["dosage"].strip(),
                route=item.get("route", "Oral").strip(),
                frequency=item["frequency"].strip(),
                duration=item["duration"].strip(),
                quantity=item["quantity"].strip(),
                instructions=item.get("instructions", "").strip(),
            )
            db.add(pi)
            created_items.append(pi)
        db.flush()
        return created_items

    @staticmethod
    def delete_items(db: Session, prescription_id: int) -> None:
        """Deletes all items for a draft prescription."""
        items = db.scalars(select(PrescriptionItem).where(PrescriptionItem.prescription_id == prescription_id)).all()
        for item in items:
            db.delete(item)
        db.flush()

    @staticmethod
    def update_draft(db: Session, prescription: Prescription, clinical_notes: Optional[str] = None) -> Prescription:
        """Updates prescription clinical notes."""
        if clinical_notes is not None:
            prescription.clinical_notes = clinical_notes.strip()
        db.flush()
        db.refresh(prescription)
        return prescription

    @staticmethod
    def issue(db: Session, prescription: Prescription) -> Prescription:
        """Formally transitions a prescription to ISSUED."""
        prescription.status = PrescriptionStatusEnum.ISSUED.value
        prescription.issued_at = datetime.now(timezone.utc)
        db.flush()
        db.refresh(prescription)
        return prescription

    @staticmethod
    def cancel(db: Session, prescription: Prescription, reason: str, cancelled_by_id: int) -> Prescription:
        """Transitions a prescription to CANCELLED."""
        prescription.status = PrescriptionStatusEnum.CANCELLED.value
        prescription.cancellation_reason = reason.strip()
        prescription.cancelled_at = datetime.now(timezone.utc)
        prescription.cancelled_by_id = cancelled_by_id
        db.flush()
        db.refresh(prescription)
        return prescription

    @staticmethod
    def list_prescriptions(
        db: Session,
        patient_id: Optional[int] = None,
        doctor_id: Optional[int] = None,
        status: Optional[str] = None,
        exclude_drafts: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[int, List[Prescription]]:
        """Lists prescriptions with filtering, pagination, and total count."""
        stmt = select(Prescription)

        if patient_id:
            stmt = stmt.where(Prescription.patient_id == patient_id)
        if doctor_id:
            stmt = stmt.where(Prescription.doctor_id == doctor_id)
        if status:
            stmt = stmt.where(Prescription.status == status)
        if exclude_drafts:
            stmt = stmt.where(Prescription.status != PrescriptionStatusEnum.DRAFT.value)

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.scalar(count_stmt) or 0

        # Paged query
        stmt = (
            stmt.options(
                selectinload(Prescription.items),
                joinedload(Prescription.document),
            )
            .order_by(Prescription.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = list(db.scalars(stmt).unique().all())
        return total, items

