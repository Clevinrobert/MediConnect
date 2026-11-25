"""
Tests for Clinical Audit Service and Administrative API Endpoints.
Covers confidential clinical content sanitization, append-only immutability,
and strict RoleEnum.ADMIN RBAC restrictions.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.audit import ClinicalAuditLog
from app.services.clinical_audit_service import ClinicalAuditService


def test_clinical_audit_metadata_sanitization():
    """Confidential clinical notes and diagnoses must be redacted from audit metadata."""
    raw_meta = {
        "appointment_id": 101,
        "clinical_notes": "Patient has severe neurological migraine with depression symptoms",
        "diagnosis": "Intracranial tension migraine",
        "treatment_plan": "Propranolol 40mg daily",
        "safe_flag": "follow_up_scheduled",
    }
    sanitized = ClinicalAuditService._sanitize_metadata(raw_meta)

    # Confidential clinical content must be replaced
    assert sanitized["clinical_notes"] == "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"
    assert sanitized["diagnosis"] == "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"
    assert sanitized["treatment_plan"] == "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"

    # Non-confidential operational metadata preserved
    assert sanitized["appointment_id"] == 101
    assert sanitized["safe_flag"] == "follow_up_scheduled"


def test_log_clinical_event_persists_sanitized_record(db_session: Session):
    """ClinicalAuditService.log_clinical_event writes sanitized record to database."""
    log_entry = ClinicalAuditService.log_clinical_event(
        db=db_session,
        action="CONSULTATION_START",
        resource_type="Appointment",
        resource_id="101",
        actor_id=1,
        actor_username="dr_sarah",
        actor_role="DOCTOR",
        patient_id=2,
        ip_address="127.0.0.1",
        outcome="SUCCESS",
        metadata={"symptoms": "Headache", "code": "ROUTINE"},
    )
    db_session.commit()

    assert log_entry.id is not None
    assert log_entry.action == "CONSULTATION_START"
    assert log_entry.metadata_["symptoms"] == "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"
    assert log_entry.metadata_["code"] == "ROUTINE"


def test_audit_log_append_only_immutability(db_session: Session):
    """Audit logs cannot be updated or deleted once recorded."""
    log_entry = ClinicalAuditService.log_clinical_event(
        db=db_session,
        action="CONSULTATION_COMPLETE",
        resource_type="Consultation",
        resource_id="5",
        actor_id=1,
        actor_username="dr_sarah",
        actor_role="DOCTOR",
        patient_id=2,
    )
    db_session.commit()

    # Attempt to modify
    log_entry.outcome = "TAMPERED"
    with pytest.raises(PermissionError):
        db_session.commit()
    db_session.rollback()

    # Attempt to delete
    db_session.delete(log_entry)
    with pytest.raises(PermissionError):
        db_session.commit()
    db_session.rollback()


def test_audit_api_rbac_strict_admin_only(
    client: TestClient,
    seed_data,
    admin_headers,
    doctor_headers,
    patient_headers,
    receptionist_headers,
):
    """Only hospital administrators may query the clinical audit log endpoint."""
    # ADMIN can access
    res_adm = client.get("/api/v1/audit/clinical-logs", headers=admin_headers)
    assert res_adm.status_code == 200
    assert "items" in res_adm.json()

    # DOCTOR is forbidden
    res_doc = client.get("/api/v1/audit/clinical-logs", headers=doctor_headers)
    assert res_doc.status_code == 403

    # PATIENT is forbidden
    res_pat = client.get("/api/v1/audit/clinical-logs", headers=patient_headers)
    assert res_pat.status_code == 403

    # RECEPTIONIST is forbidden
    res_rec = client.get("/api/v1/audit/clinical-logs", headers=receptionist_headers)
    assert res_rec.status_code == 403

    # Unauthenticated is unauthorized
    res_anon = client.get("/api/v1/audit/clinical-logs")
    assert res_anon.status_code == 401

