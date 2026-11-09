"""
Prescriptions API Endpoints
REST endpoints for electronic prescription management, medication items,
status transitions (DRAFT -> ISSUED -> CANCELLED), and PDF document downloads.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user, require_role
from django.core.exceptions import PermissionDenied, ValidationError
from shared.permissions.rbac import RoleEnum
from shared.services.prescription_service import PrescriptionService
from shared.services.prescription_document_service import PrescriptionDocumentService

router = APIRouter(prefix="/prescriptions", tags=["Prescriptions"])


class MedicationItemSchema(BaseModel):
    medication_name: str = Field(..., min_length=1)
    strength: Optional[str] = ""
    dosage: str = Field(..., min_length=1)
    route: Optional[str] = "Oral"
    frequency: str = Field(..., min_length=1)
    duration: str = Field(..., min_length=1)
    quantity: str = Field(..., min_length=1)
    instructions: Optional[str] = ""


class PrescriptionCreateRequest(BaseModel):
    consultation_id: int
    items: List[MedicationItemSchema] = Field(..., min_length=1)
    clinical_notes: Optional[str] = ""


class PrescriptionUpdateRequest(BaseModel):
    items: Optional[List[MedicationItemSchema]] = None
    clinical_notes: Optional[str] = None


class PrescriptionCancelRequest(BaseModel):
    reason: str = Field(..., min_length=3)


@router.get("")
def list_prescriptions(
    patient_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    request: Request = None,
    current_user: dict = Depends(get_current_user)
):
    """
    Lists prescriptions visible to the authenticated user.
    Patients view their own. Doctors view prescriptions they authored.
    """
    client_ip = request.client.host if request and request.client else None
    try:
        res = PrescriptionService.list_prescriptions(
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            patient_id=patient_id,
            status=status_filter,
            page=page,
            page_size=page_size,
            ip_address=client_ip
        )
        return {
            "items": res,
            "total": len(res),
            "page": page,
            "page_size": page_size
        }
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_prescription_draft(
    payload: PrescriptionCreateRequest,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Creates an electronic prescription in DRAFT status for an active consultation.
    Restricted to the treating physician.
    """
    client_ip = request.client.host if request.client else None
    items_data = [item.model_dump() for item in payload.items]
    try:
        prescription = PrescriptionService.create_prescription_draft(
            consultation_id=payload.consultation_id,
            items=items_data,
            clinical_notes=payload.clinical_notes or "",
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return prescription
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{prescription_id}")
def get_prescription(
    prescription_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """
    Retrieves full prescription details.
    """
    client_ip = request.client.host if request.client else None
    try:
        rx = PrescriptionService.get_prescription(
            prescription_id=prescription_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return rx
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.put("/{prescription_id}")
def update_prescription_draft(
    prescription_id: int,
    payload: PrescriptionUpdateRequest,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Updates prescription draft medication items and clinical instructions.
    Only draft prescriptions can be modified.
    """
    client_ip = request.client.host if request.client else None
    items_data = [item.model_dump() for item in payload.items] if payload.items is not None else None
    try:
        updated = PrescriptionService.update_prescription_draft(
            prescription_id=prescription_id,
            items=items_data,
            clinical_notes=payload.clinical_notes,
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


@router.post("/{prescription_id}/issue")
def issue_prescription(
    prescription_id: int,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Officially issues the electronic prescription.
    Transitions status to ISSUED, creates signed PDF document, and locks prescription from edits.
    """
    client_ip = request.client.host if request.client else None
    try:
        issued = PrescriptionService.issue_prescription(
            prescription_id=prescription_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return issued
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{prescription_id}/cancel")
def cancel_prescription(
    prescription_id: int,
    payload: PrescriptionCancelRequest,
    request: Request,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value]))
):
    """
    Cancels an active prescription with mandatory audit reason.
    """
    client_ip = request.client.host if request.client else None
    try:
        cancelled = PrescriptionService.cancel_prescription(
            prescription_id=prescription_id,
            cancellation_reason=payload.reason,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        return cancelled
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{prescription_id}/download")
def download_prescription_pdf(
    prescription_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """
    Securely downloads the generated ReportLab PDF with SHA-256 integrity verification.
    """
    client_ip = request.client.host if request.client else None
    try:
        doc_info = PrescriptionDocumentService.get_document_for_download(
            prescription_id=prescription_id,
            requesting_user_id=current_user["id"],
            user_roles=current_user.get("roles", []),
            ip_address=client_ip
        )
        headers = {
            "Content-Disposition": f'attachment; filename="{doc_info["filename"]}"',
            "Cache-Control": "private, no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
        return FileResponse(
            path=doc_info["file_path"],
            filename=doc_info["filename"],
            media_type=doc_info["content_type"],
            headers=headers
        )
    except (PermissionDenied, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription PDF not found or not yet generated.")
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

