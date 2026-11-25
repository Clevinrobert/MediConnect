"""
Prescription Document Pydantic Schemas.
"""

from typing import Optional
from pydantic import BaseModel


class PrescriptionDocumentResponse(BaseModel):
    """Generated prescription PDF metadata response."""
    document_uuid: str
    file_path: str
    file_checksum_sha256: str
    file_size_bytes: int
    generated_at: Optional[str] = None


class DocumentVerifyResponse(BaseModel):
    """Verification response for cryptographic file integrity."""
    valid: bool
    document_uuid: str
    checksum_sha256: str
    file_size_bytes: int
    message: str

