"""
Clinical Audit Pydantic Schemas.
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class ClinicalAuditItem(BaseModel):
    """Single clinical audit log entry."""
    id: int
    actor_id: Optional[int] = None
    actor_username: str = "anonymous"
    actor_role: str = "UNKNOWN"
    action: str
    resource_type: str
    resource_id: str
    patient_id: Optional[int] = None
    ip_address: Optional[str] = None
    timestamp: Optional[str] = None
    outcome: str = "SUCCESS"
    metadata: Dict[str, Any] = {}


class ClinicalAuditListResponse(BaseModel):
    """Paginated audit list for administrative oversight."""
    total: int
    limit: int
    offset: int
    items: List[ClinicalAuditItem] = []

