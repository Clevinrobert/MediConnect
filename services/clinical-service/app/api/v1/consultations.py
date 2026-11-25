"""
Consultations API Router
REST endpoints for starting, updating, completing, and amending clinical consultations.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user, require_role
from app.core.security import AuthenticatedPrincipal, RoleEnum
from app.services.consultation_service import ConsultationService
from app.schemas.consultation import (
    ConsultationStartRequest,
    ConsultationDraftRequest,
    ConsultationAmendmentRequest,
    ConsultationResponse,
    AmendmentResponse,
)

router = APIRouter(prefix="/consultations", tags=["Consultations"])


@router.post("/start", response_model=ConsultationResponse, status_code=status.HTTP_201_CREATED)
def start_consultation(
    payload: ConsultationStartRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """
    Starts a clinical consultation for an authorized appointment.
    Restricted strictly to the assigned treating doctor. Synchronizes appointment to IN_PROGRESS.
    """
    client_ip = request.client.host if request.client else None
    try:
        consultation = ConsultationService.start_consultation(
            db=db,
            appointment_id=payload.appointment_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return consultation
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Internal error: {str(exc)}")


@router.get("/{consultation_id}", response_model=ConsultationResponse)
def get_consultation(
    consultation_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """
    Retrieves consultation details with strict object-level access verification.
    Only the owning patient or the treating doctor may access.
    """
    client_ip = request.client.host if request.client else None
    try:
        consultation = ConsultationService.get_consultation(
            db=db,
            consultation_id=consultation_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        return consultation
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))


@router.put("/{consultation_id}/draft", response_model=ConsultationResponse)
def save_consultation_draft(
    consultation_id: int,
    payload: ConsultationDraftRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """
    Saves consultation draft documentation.
    Cannot directly overwrite a COMPLETED consultation.
    """
    client_ip = request.client.host if request.client else None
    try:
        updated = ConsultationService.save_consultation_draft(
            db=db,
            consultation_id=consultation_id,
            chief_complaint=payload.chief_complaint,
            examination_notes=payload.examination_notes,
            diagnosis=payload.diagnosis,
            treatment_plan=payload.treatment_plan,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return updated
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.post("/{consultation_id}/complete", response_model=ConsultationResponse)
def complete_consultation(
    consultation_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """
    Finalizes and locks a clinical consultation.
    Synchronizes appointment status to COMPLETED.
    """
    client_ip = request.client.host if request.client else None
    try:
        completed = ConsultationService.complete_consultation(
            db=db,
            consultation_id=consultation_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return completed
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.post("/{consultation_id}/amendments", response_model=AmendmentResponse, status_code=status.HTTP_201_CREATED)
def add_amendment(
    consultation_id: int,
    payload: ConsultationAmendmentRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """
    Appends an auditable amendment to a completed consultation.
    """
    client_ip = request.client.host if request.client else None
    try:
        amendment = ConsultationService.add_amendment(
            db=db,
            consultation_id=consultation_id,
            amendment_note=payload.amendment_note,
            reason=payload.reason,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return amendment
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.get("/{consultation_id}/amendments", response_model=List[AmendmentResponse])
def get_amendments(
    consultation_id: int,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """Retrieves all amendments for a consultation."""
    from app.repositories.consultation_repository import ConsultationRepository
    c = ConsultationRepository.get_by_id(db, consultation_id)
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consultation not found.")

    patient_user_id = None
    doctor_user_id = None
    try:
        from app.models.external import PatientProfile, DoctorProfile
        pat = db.get(PatientProfile, c.patient_id)
        if pat:
            patient_user_id = pat.user_id
        doc = db.get(DoctorProfile, c.doctor_id)
        if doc:
            doctor_user_id = doc.user_id
    except Exception:
        pass

    is_patient = (
        c.patient_id == current_user.user_id
        or (patient_user_id is not None and patient_user_id == current_user.user_id)
        or (getattr(c, "patient", None) and getattr(c.patient, "user_id", None) == current_user.user_id)
    )
    is_doctor = (
        c.doctor_id == current_user.user_id
        or (doctor_user_id is not None and doctor_user_id == current_user.user_id)
        or (getattr(c, "doctor", None) and getattr(c.doctor, "user_id", None) == current_user.user_id)
    )
    if not (is_patient or is_doctor):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access Denied.")

    amendments = ConsultationRepository.list_amendments(db, consultation_id)
    return [
        {
            "id": a.id,
            "consultation_id": a.consultation_id,
            "amended_by_name": getattr(getattr(a, "amended_by", None), "username", None) or f"User #{a.amended_by_id}",
            "amendment_note": getattr(a, "amendment_notes", getattr(a, "amendment_note", "")),
            "reason": a.reason,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in amendments
    ]

