"""
Clinical Audit Service
Manages immutable, append-only clinical audit tracking with confidential content sanitization.
"""

from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from app.core.security import RoleEnum
from app.repositories.audit_repository import AuditRepository


class ClinicalAuditService:
    """Centralized service for immutable clinical access auditing."""

    # Sensitive medical keywords that must never leak into ordinary audit logs
    REDACTION_KEYS = {
        "note", "notes", "diagnosis", "examination", "complaint",
        "treatment", "medicine", "instructions", "clinical_notes",
        "symptom", "symptoms", "prescription_notes",
    }

    @classmethod
    def sanitize_metadata(cls, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Sanitizes audit metadata by masking clinical notes, diagnoses, and treatments
        to ensure confidential medical data is never leaked into audit indexes.
        """
        if not metadata or not isinstance(metadata, dict):
            return {}

        clean = {}
        for k, v in metadata.items():
            k_lower = k.lower()
            if any(sensitive in k_lower for sensitive in cls.REDACTION_KEYS):
                clean[k] = "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"
            elif isinstance(v, (int, float, bool, str)):
                clean[k] = v
            else:
                clean[k] = str(v)
        return clean

    _sanitize_metadata = sanitize_metadata

    @classmethod
    def log_clinical_event(
        cls,
        db: Session,
        action: str,
        resource_type: str,
        resource_id: str,
        actor_id: Optional[int] = None,
        actor_username: str = "",
        actor_role: str = "",
        patient_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        outcome: str = "SUCCESS",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Any]:
        """
        Appends a sanitized clinical audit log entry.
        Failsafe: Logging failures are caught so they do not crash the primary clinical workflow.
        """
        clean_metadata = cls.sanitize_metadata(metadata)

        try:
            return AuditRepository.create_log_entry(
                db=db,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                actor_id=actor_id,
                actor_username=actor_username or "anonymous",
                actor_role=actor_role or "UNKNOWN",
                patient_id=patient_id,
                ip_address=ip_address,
                outcome=outcome,
                metadata=clean_metadata,
            )
        except Exception:
            # Failsafe: Do not allow logging exceptions to crash active patient care operations
            return None

    @classmethod
    def list_audit_logs(
        cls,
        db: Session,
        requesting_user_id: int,
        user_roles: List[str],
        patient_id: Optional[int] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[int, List[Dict[str, Any]]]:
        """
        Lists clinical audit logs. Strictly restricted to administrative oversight (ADMIN).
        """
        if RoleEnum.ADMIN.value not in [r.upper() for r in user_roles]:
            raise PermissionError("Access Denied: Only hospital administrators can access clinical audit logs.")

        total, entries = AuditRepository.list_logs(
            db=db,
            patient_id=patient_id,
            action=action,
            resource_type=resource_type,
            limit=limit,
            offset=offset,
        )

        serialized = [
            {
                "id": e.id,
                "actor_id": e.actor_id,
                "actor_username": e.actor_username,
                "actor_role": e.actor_role,
                "action": e.action,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "patient_id": e.patient_id,
                "ip_address": e.ip_address,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                "outcome": e.outcome,
                "metadata": e.metadata_,
            }
            for e in entries
        ]
        return total, serialized
