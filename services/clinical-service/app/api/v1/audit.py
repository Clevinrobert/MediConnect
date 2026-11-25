"""
Clinical Audit API Router
Administrative endpoints for querying append-only clinical audit logs.
Strictly restricted to RoleEnum.ADMIN.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import require_role
from app.core.security import AuthenticatedPrincipal, RoleEnum
from app.services.clinical_audit_service import ClinicalAuditService
from app.schemas.audit import ClinicalAuditListResponse

router = APIRouter(prefix="/audit", tags=["Clinical Audit"])


@router.get("/clinical-logs", response_model=ClinicalAuditListResponse)
def list_clinical_audit_logs(
    patient_id: Optional[int] = Query(None),
    action: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.ADMIN.value])),
):
    """
    Lists clinical audit logs.
    Strictly restricted to hospital administrators for compliance and privacy auditing.
    """
    try:
        total, logs = ClinicalAuditService.list_audit_logs(
            db=db,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            patient_id=patient_id,
            action=action,
            resource_type=resource_type,
            limit=limit,
            offset=offset,
        )
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": logs,
        }
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))

