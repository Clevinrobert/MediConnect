"""
Document Repository
Encapsulates database access for PrescriptionDocument records.
"""

from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.prescription import PrescriptionDocument


class DocumentRepository:
    """Database repository for PrescriptionDocument records."""

    @staticmethod
    def get_by_prescription_id(db: Session, prescription_id: int) -> Optional[PrescriptionDocument]:
        """Fetches document metadata for a given prescription ID."""
        stmt = select(PrescriptionDocument).where(PrescriptionDocument.prescription_id == prescription_id)
        return db.scalars(stmt).first()

    @staticmethod
    def get_by_uuid(db: Session, document_uuid: str) -> Optional[PrescriptionDocument]:
        """Fetches document metadata by unique document UUID."""
        stmt = select(PrescriptionDocument).where(PrescriptionDocument.document_uuid == document_uuid)
        return db.scalars(stmt).first()

    @staticmethod
    def create_or_update(
        db: Session,
        prescription_id: int,
        document_uuid: str,
        file_path: str,
        file_checksum_sha256: str,
        file_size_bytes: int,
        generated_by_id: Optional[int] = None,
    ) -> PrescriptionDocument:
        """Creates or updates a prescription document metadata record."""
        existing = DocumentRepository.get_by_prescription_id(db, prescription_id)
        if existing:
            existing.document_uuid = document_uuid
            existing.file_path = file_path
            existing.file_checksum_sha256 = file_checksum_sha256
            existing.file_size_bytes = file_size_bytes
            existing.generated_by_id = generated_by_id
            db.flush()
            db.refresh(existing)
            return existing

        doc = PrescriptionDocument(
            prescription_id=prescription_id,
            document_uuid=document_uuid,
            file_path=file_path,
            file_checksum_sha256=file_checksum_sha256,
            file_size_bytes=file_size_bytes,
            generated_by_id=generated_by_id,
        )
        db.add(doc)
        db.flush()
        db.refresh(doc)
        return doc

