"""
Patient Clinical History API Router
REST endpoints for retrieving a patient's historical completed encounters and prescriptions.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user
from app.core.security import AuthenticatedPrincipal
from app.services.consultation_service import ConsultationService
from app.schemas.patient_history import PatientClinicalHistoryResponse

router = APIRouter(prefix="/patients", tags=["Patient Clinical History"])


@router.get("/{patient_id}/clinical-history", response_model=PatientClinicalHistoryResponse)
def get_patient_clinical_history(
    patient_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    request: Request = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """
    Retrieves patient's historical completed consultations and issued prescriptions.
    Enforces patient ownership or active doctor care relationship.
    Receptionists and Administrators are strictly denied.
    """
    client_ip = request.client.host if request and request.client else None
    try:
        history = ConsultationService.get_patient_clinical_history(
            db=db,
            patient_id=patient_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            page=page,
            page_size=page_size,
            ip_address=client_ip,
        )
        return history
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))

