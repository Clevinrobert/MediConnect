"""
Consultations API Endpoints
REST endpoints for doctor consultation workflows, clinical notes,
diagnoses, treatment plans, completion, and auditable amendments.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user, require_role
from django.core.exceptions import PermissionDenied, ValidationError
from shared.permissions.rbac import RoleEnum
from shared.services.consultation_service import ConsultationService

router = APIRouter(prefix="/consultations", tags=["Consultations"])


class ConsultationStartRequest(BaseModel):
    appointment_id: int


class ConsultationDraftRequest(BaseModel):
    chief_complaint: str = ""
    examination_notes: str = ""
    diagnosis: str = ""
    treatment_plan: str = ""


class ConsultationAmendmentRequest(BaseModel):
    amendment_note: str = Field(..., min_length=3)
    reason: str = Field(..., min_length=3)


@router.post("/start", status_code=status.HTTP_201_CREATED)
def start_consultation(
    payload: ConsultationStartRequest,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Starts a clinical consultation for an authorized appointment.
    Restricted strictly to the assigned treating doctor. Transitions appointment to IN_PROGRESS.
    """
    client_ip = request.client.host if request.client else None
    try:
        consultation = ConsultationService.start_consultation(
            appointment_id=payload.appointment_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return consultation
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{consultation_id}")
def get_consultation(
    consultation_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """
    Retrieves full consultation details.
    Restricted to the treating doctor or the patient.
    """
    client_ip = request.client.host if request.client else None
    try:
        consultation = ConsultationService.get_consultation(
            consultation_id=consultation_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return consultation
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.put("/{consultation_id}/draft")
def save_consultation_draft(
    consultation_id: int,
    payload: ConsultationDraftRequest,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Saves work-in-progress clinical consultation notes, diagnoses, and treatment plans.
    """
    client_ip = request.client.host if request.client else None
    try:
        updated = ConsultationService.save_consultation_draft(
            consultation_id=consultation_id,
            chief_complaint=payload.chief_complaint,
            examination_notes=payload.examination_notes,
            diagnosis=payload.diagnosis,
            treatment_plan=payload.treatment_plan,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return updated
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{consultation_id}/complete")
def complete_consultation(
    consultation_id: int,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Finalizes and locks clinical consultation.
    Synchronizes appointment status to COMPLETED and audits completion.
    """
    client_ip = request.client.host if request.client else None
    try:
        completed = ConsultationService.complete_consultation(
            consultation_id=consultation_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return completed
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{consultation_id}/amendments", status_code=status.HTTP_201_CREATED)
def add_amendment(
    consultation_id: int,
    payload: ConsultationAmendmentRequest,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Appends an auditable addendum/revision to a completed consultation.
    Preserves original notes without overwriting historical records.
    """
    client_ip = request.client.host if request.client else None
    try:
        amendment = ConsultationService.add_amendment(
            consultation_id=consultation_id,
            amendment_note=payload.amendment_note,
            reason=payload.reason,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return amendment
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

