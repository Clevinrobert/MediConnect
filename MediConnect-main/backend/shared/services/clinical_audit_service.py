"""
Clinical Audit Service
Append-only clinical event tracking for consultations, electronic prescriptions,
medical record views, and document access.
"""

from typing import Optional, Dict, Any, List
from django.core.exceptions import PermissionDenied
from shared.permissions.rbac import RoleEnum


class ClinicalAuditService:
    """Centralized service for immutable clinical access auditing."""

    @staticmethod
    def log_clinical_event(
        action: str,
        resource_type: str,
        resource_id: str,
        actor_id: Optional[int] = None,
        actor_username: str = "",
        actor_role: str = "",
        patient_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        outcome: str = "SUCCESS",
        metadata: Optional[Dict[str, Any]] = None
    ) -> Any:
        """
        Records an append-only clinical audit log entry.
        Sanitizes metadata to ensure confidential clinical notes, diagnosis bodies,
        or drug payloads are never leaked into the audit index.
        """
        from apps.core.models import ClinicalAuditLog

        # Sanitize metadata: strip any potential sensitive text fields
        clean_metadata = {}
        if metadata and isinstance(metadata, dict):
            for k, v in metadata.items():
                if k.lower() in ["note", "notes", "diagnosis", "examination", "complaint", "treatment", "medicine", "instructions"]:
                    clean_metadata[k] = "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"
                elif isinstance(v, (int, float, bool, str)):
                    clean_metadata[k] = v
                else:
                    clean_metadata[k] = str(v)

        try:
            audit_entry = ClinicalAuditLog.objects.create(
                actor_id=actor_id,
                actor_username=actor_username[:150] if actor_username else "anonymous",
                actor_role=actor_role[:50] if actor_role else "UNKNOWN",
                action=action[:64],
                resource_type=resource_type[:64],
                resource_id=str(resource_id)[:128],
                patient_id=patient_id,
                ip_address=ip_address,
                outcome=outcome[:20],
                metadata=clean_metadata
            )
            return audit_entry
        except Exception:
            # Failsafe: logging must not crash primary critical workflows, but return None
            return None

    @staticmethod
    def list_audit_logs(
        requesting_user_id: int,
        user_roles: List[str],
        patient_id: Optional[int] = None,
        action: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Retrieves clinical audit logs.
        Strictly restricted to administrative oversight (RoleEnum.ADMIN).
        """
        if RoleEnum.ADMIN.value not in user_roles:
            raise PermissionDenied("Access Denied: Only hospital administrators can access clinical audit logs.")

        from apps.core.models import ClinicalAuditLog

        qs = ClinicalAuditLog.objects.all().order_by("-timestamp")
        if patient_id:
            qs = qs.filter(patient_id=patient_id)
        if action:
            qs = qs.filter(action=action)

        entries = qs[offset: offset + limit]
        return [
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
                "timestamp": e.timestamp.isoformat(),
                "outcome": e.outcome,
                "metadata": e.metadata,
            }
            for e in entries
        ]

