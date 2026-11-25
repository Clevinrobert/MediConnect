"""
Clinical Audit Repository
Encapsulates append-only database operations for ClinicalAuditLog.
"""

from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.models.audit import ClinicalAuditLog


class AuditRepository:
    """Database repository for append-only ClinicalAuditLog records."""

    @staticmethod
    def create_log_entry(
        db: Session,
        action: str,
        resource_type: str,
        resource_id: str,
        actor_id: Optional[int] = None,
        actor_username: str = "anonymous",
        actor_role: str = "UNKNOWN",
        patient_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        outcome: str = "SUCCESS",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ClinicalAuditLog:
        """
        Appends a new clinical audit log record to the database.
        Never updates or deletes records.
        """
        log = ClinicalAuditLog(
            actor_id=actor_id,
            actor_username=actor_username[:150] if actor_username else "anonymous",
            actor_role=actor_role[:50] if actor_role else "UNKNOWN",
            action=action[:64],
            resource_type=resource_type[:64],
            resource_id=str(resource_id)[:128],
            patient_id=patient_id,
            ip_address=ip_address,
            outcome=outcome[:20],
            metadata_=metadata or {},
        )
        db.add(log)
        db.flush()
        db.refresh(log)
        return log

    @staticmethod
    def list_logs(
        db: Session,
        patient_id: Optional[int] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[int, List[ClinicalAuditLog]]:
        """Retrieves paginated audit logs for authorized administrative oversight."""
        stmt = select(ClinicalAuditLog)

        if patient_id:
            stmt = stmt.where(ClinicalAuditLog.patient_id == patient_id)
        if action:
            stmt = stmt.where(ClinicalAuditLog.action == action)
        if resource_type:
            stmt = stmt.where(ClinicalAuditLog.resource_type == resource_type)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.scalar(count_stmt) or 0

        stmt = stmt.order_by(ClinicalAuditLog.timestamp.desc()).offset(offset).limit(limit)
        items = list(db.scalars(stmt).all())
        return total, items

