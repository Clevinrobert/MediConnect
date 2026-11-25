"""
Prescription Documents API Router
Handles PDF document generation, SHA-256 integrity verification, and authorized file streaming.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user
from app.core.security import AuthenticatedPrincipal
from app.services.prescription_document_service import PrescriptionDocumentService
from app.schemas.document import PrescriptionDocumentResponse, DocumentVerifyResponse

router = APIRouter(prefix="/prescriptions/{prescription_id}", tags=["Prescription Documents"])


@router.post("/document/generate", response_model=PrescriptionDocumentResponse, status_code=status.HTTP_201_CREATED)
def generate_document(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """Generates a tamper-evident ReportLab PDF for an ISSUED prescription."""
    client_ip = request.client.host if request.client else None
    try:
        doc_info = PrescriptionDocumentService.generate_prescription_document(
            db=db,
            prescription_id=prescription_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return doc_info
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.get("/download")
def download_document(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """
    Authorizes, verifies cryptographic SHA-256 integrity, and streams the prescription PDF.
    """
    client_ip = request.client.host if request.client else None
    try:
        result = PrescriptionDocumentService.get_document_for_download(
            db=db,
            prescription_id=prescription_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()

        return FileResponse(
            path=str(result["file_path"]),
            filename=result["filename"],
            media_type=result["content_type"],
            headers={
                "Cache-Control": "private, no-store, no-cache, must-revalidate",
                "X-Document-UUID": result["document_uuid"],
                "X-Document-SHA256": result["checksum_sha256"],
            },
        )
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except FileNotFoundError as fne:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(fne))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.get("/document/verify", response_model=DocumentVerifyResponse)
def verify_document_integrity(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """Cryptographically verifies that the stored PDF on disk matches its registered SHA-256."""
    client_ip = request.client.host if request.client else None
    try:
        result = PrescriptionDocumentService.verify_prescription_document(
            db=db,
            prescription_id=prescription_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return result
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except FileNotFoundError as fne:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(fne))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
