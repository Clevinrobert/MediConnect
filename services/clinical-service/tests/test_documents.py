"""
Tests for Prescription Document Generation, Cryptographic SHA-256 Verification,
Path-Traversal Defenses, and Authorized Streaming.
"""

import os
import io
import hashlib
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from app.services.prescription_document_service import PrescriptionDocumentService


@pytest.fixture
def issued_prescription_id(client: TestClient, seed_data, doctor_headers, tmp_path) -> int:
    """Creates and issues a prescription, configuring a temporary document storage root."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        c_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = c_res.json()["id"]

    create_payload = {
        "consultation_id": c_id,
        "clinical_notes": "Issued prescription for document generation tests",
        "items": [
            {
                "medication_name": "Amoxicillin-Clavulanate",
                "strength": "875/125mg",
                "dosage": "1 tablet",
                "route": "Oral",
                "frequency": "Twice daily with meals",
                "duration": "10 days",
                "quantity": "20 tablets",
                "instructions": "Take at equal intervals with food.",
            }
        ],
    }
    rx = client.post("/api/v1/prescriptions", json=create_payload, headers=doctor_headers).json()
    rx_id = rx["id"]

    # Issue prescription
    client.post(f"/api/v1/prescriptions/{rx_id}/issue", headers=doctor_headers)
    return rx_id


def test_generate_and_download_prescription_document(
    client: TestClient,
    issued_prescription_id: int,
    doctor_headers,
    patient_headers,
    other_patient_headers,
    tmp_path,
    monkeypatch,
):
    """
    Verifies ReportLab PDF document generation:
    1. Generates PDF in isolated temporary directory.
    2. Validates SHA-256 cryptographic registration.
    3. Streams PDF with correct MIME type and headers.
    4. Enforces RBAC download access.
    """
    monkeypatch.setenv("MEDICONNECT_DOCUMENT_ROOT", str(tmp_path))

    # Generate document
    gen_res = client.post(
        f"/api/v1/prescriptions/{issued_prescription_id}/document/generate",
        headers=doctor_headers,
    )
    assert gen_res.status_code == 201
    doc_meta = gen_res.json()
    assert doc_meta["file_checksum_sha256"] is not None
    assert doc_meta["file_size_bytes"] > 0
    assert doc_meta["document_uuid"] is not None

    # Verify physical file existence and SHA-256 match
    disk_path = tmp_path / doc_meta["file_path"]
    assert disk_path.exists()
    with open(disk_path, "rb") as f:
        file_bytes = f.read()
    actual_hash = hashlib.sha256(file_bytes).hexdigest()
    assert actual_hash == doc_meta["file_checksum_sha256"]

    # Verify PDF magic bytes (%PDF)
    assert file_bytes.startswith(b"%PDF")

    # Treating doctor can download
    doc_dl_res = client.get(f"/api/v1/prescriptions/{issued_prescription_id}/download", headers=doctor_headers)
    assert doc_dl_res.status_code == 200
    assert doc_dl_res.headers["Content-Type"] == "application/pdf"
    assert doc_dl_res.headers["X-Document-SHA256"] == actual_hash

    # Owning patient can download
    pat_dl_res = client.get(f"/api/v1/prescriptions/{issued_prescription_id}/download", headers=patient_headers)
    assert pat_dl_res.status_code == 200

    # Unrelated patient is blocked
    other_dl_res = client.get(f"/api/v1/prescriptions/{issued_prescription_id}/download", headers=other_patient_headers)
    assert other_dl_res.status_code == 403


def test_verify_document_integrity_and_tampering_detection(
    client: TestClient,
    issued_prescription_id: int,
    doctor_headers,
    tmp_path,
    monkeypatch,
):
    """Verifies that tampering with document bytes on disk is detected as TAMPERED."""
    monkeypatch.setenv("MEDICONNECT_DOCUMENT_ROOT", str(tmp_path))

    # Generate document
    gen_res = client.post(
        f"/api/v1/prescriptions/{issued_prescription_id}/document/generate",
        headers=doctor_headers,
    )
    assert gen_res.status_code == 201
    doc_meta = gen_res.json()

    # Step 1: Verify intact file
    verify_res = client.get(
        f"/api/v1/prescriptions/{issued_prescription_id}/document/verify",
        headers=doctor_headers,
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["valid"] is True

    # Step 2: Tamper with physical file bytes on disk
    disk_path = tmp_path / doc_meta["file_path"]
    with open(disk_path, "ab") as f:
        f.write(b"\n%MALICIOUS_TAMPERED_CONTENT%\n")

    # Step 3: Re-verify should detect mismatch
    tampered_res = client.get(
        f"/api/v1/prescriptions/{issued_prescription_id}/document/verify",
        headers=doctor_headers,
    )
    assert tampered_res.status_code == 200
    assert tampered_res.json()["valid"] is False
    assert "mismatch" in tampered_res.json()["message"].lower()


def test_path_traversal_defense(tmp_path, monkeypatch):
    """Verifies that resolve_safe_path rejects directory traversal attempts."""
    monkeypatch.setenv("MEDICONNECT_DOCUMENT_ROOT", str(tmp_path))

    safe_root = PrescriptionDocumentService.get_document_root()

    # Legitimate relative path
    safe_path = PrescriptionDocumentService.resolve_safe_path("2026/11/doc1.pdf")
    assert safe_path == (safe_root / "2026/11/doc1.pdf").resolve()

    # Traversal attempts must raise PermissionError or ValueError
    with pytest.raises((PermissionError, ValueError)):
        PrescriptionDocumentService.resolve_safe_path("../../etc/passwd")

    with pytest.raises((PermissionError, ValueError)):
        PrescriptionDocumentService.resolve_safe_path("..\\..\\Windows\\System32\\cmd.exe")


def test_missing_document_file_returns_404(
    client: TestClient,
    issued_prescription_id: int,
    doctor_headers,
    tmp_path,
    monkeypatch,
):
    """Verifies that when a document DB record exists but file is missing on disk, 404 is returned."""
    monkeypatch.setenv("MEDICONNECT_DOCUMENT_ROOT", str(tmp_path))

    # Generate document
    gen_res = client.post(
        f"/api/v1/prescriptions/{issued_prescription_id}/document/generate",
        headers=doctor_headers,
    )
    doc_meta = gen_res.json()

    # Remove the file from disk
    disk_path = tmp_path / doc_meta["file_path"]
    if disk_path.exists():
        disk_path.unlink()

    # Download returns 404
    dl_res = client.get(f"/api/v1/prescriptions/{issued_prescription_id}/download", headers=doctor_headers)
    assert dl_res.status_code == 404
