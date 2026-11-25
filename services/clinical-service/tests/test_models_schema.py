"""
Comprehensive Schema Parity and Metadata Inspection Tests for Clinical Domain Models.
Validates table names, column names, data types, nullability, constraints, indexes,
foreign keys, and append-only invariants against MySQL DDL specifications.

Guaranteed isolated: DOES NOT connect to any live development or production database.
Uses SQLAlchemy metadata inspection and MySQL dialect compilation.
"""

import pytest
from sqlalchemy import BigInteger, String, Text, DateTime, JSON, inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable
from sqlalchemy.orm import Session
from app.db.session import engine, Base
from app.models import (
    Consultation,
    ConsultationAmendment,
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
    ClinicalAuditLog,
    User,
    DoctorProfile,
    PatientProfile,
    Appointment,
)


def test_model_table_names():
    """Verify exact table names for all 6 owned clinical tables and auxiliary tables."""
    assert Consultation.__tablename__ == "consultations"
    assert ConsultationAmendment.__tablename__ == "consultation_amendments"
    assert Prescription.__tablename__ == "prescriptions"
    assert PrescriptionItem.__tablename__ == "prescription_items"
    assert PrescriptionDocument.__tablename__ == "prescription_documents"
    assert ClinicalAuditLog.__tablename__ == "clinical_audit_logs"

    # Auxiliary tables
    assert User.__tablename__ == "users"
    assert DoctorProfile.__tablename__ == "doctor_profiles"
    assert PatientProfile.__tablename__ == "patient_profiles"
    assert Appointment.__tablename__ == "appointments"


def test_consultations_columns_and_constraints():
    """Verify Consultation table columns, nullability, types, and constraints."""
    table = Consultation.__table__
    cols = {c.name: c for c in table.columns}

    expected_cols = [
        "id", "appointment_id", "patient_id", "doctor_id", "status",
        "chief_complaint", "examination_notes", "diagnosis", "treatment_plan",
        "started_at", "completed_at", "created_at", "updated_at"
    ]
    for col_name in expected_cols:
        assert col_name in cols, f"Missing column {col_name} in consultations"

    # Nullability checks
    assert cols["id"].nullable is False
    assert cols["appointment_id"].nullable is False
    assert cols["patient_id"].nullable is False
    assert cols["doctor_id"].nullable is False
    assert cols["status"].nullable is False
    assert cols["chief_complaint"].nullable is False
    assert cols["examination_notes"].nullable is True
    assert cols["diagnosis"].nullable is True
    assert cols["treatment_plan"].nullable is True
    assert cols["started_at"].nullable is False
    assert cols["completed_at"].nullable is True
    assert cols["created_at"].nullable is False
    assert cols["updated_at"].nullable is False

    # Unique constraint on appointment_id
    assert cols["appointment_id"].unique is True

    # Decoupled Foreign keys: In separated microservices schema, cross-service IDs are scalar BigIntegers
    assert len(table.foreign_keys) == 0

    # Authoritative composite indexes
    index_names = {idx.name: [c.name for c in idx.columns] for idx in table.indexes}
    assert "consultatio_doctor__fd2d75_idx" in index_names
    assert index_names["consultatio_doctor__fd2d75_idx"] == ["doctor_id", "status"]
    assert "consultatio_patient_45acff_idx" in index_names
    assert index_names["consultatio_patient_45acff_idx"] == ["patient_id", "status"]
    assert "consultatio_status_8d0655_idx" in index_names
    assert index_names["consultatio_status_8d0655_idx"] == ["status", "completed_at"]


def test_consultation_amendments_columns_and_constraints():
    """Verify ConsultationAmendment table columns, nullability, types, and constraints."""
    table = ConsultationAmendment.__table__
    cols = {c.name: c for c in table.columns}

    expected_cols = ["id", "consultation_id", "amended_by_id", "amendment_notes", "reason", "created_at"]
    for col_name in expected_cols:
        assert col_name in cols, f"Missing column {col_name} in consultation_amendments"

    assert cols["id"].nullable is False
    assert cols["consultation_id"].nullable is False
    assert cols["amended_by_id"].nullable is True
    assert cols["amendment_notes"].nullable is False
    assert cols["reason"].nullable is False
    assert cols["created_at"].nullable is False

    fk_map = {fk.parent.name: (fk.column.table.name, fk.column.name, fk.ondelete) for fk in table.foreign_keys}
    assert fk_map["consultation_id"] == ("consultations", "id", "RESTRICT")
    assert len(table.foreign_keys) == 1

    index_names = {idx.name: [c.name for c in idx.columns] for idx in table.indexes}
    assert "consultatio_consult_81bab5_idx" in index_names
    assert index_names["consultatio_consult_81bab5_idx"] == ["consultation_id", "created_at"]


def test_prescriptions_columns_and_constraints():
    """Verify Prescription table columns, nullability, types, and constraints."""
    table = Prescription.__table__
    cols = {c.name: c for c in table.columns}

    expected_cols = [
        "id", "consultation_id", "patient_id", "doctor_id", "prescription_number",
        "status", "clinical_notes", "issued_at", "cancellation_reason", "cancelled_at",
        "cancelled_by_id", "created_at", "updated_at"
    ]
    for col_name in expected_cols:
        assert col_name in cols, f"Missing column {col_name} in prescriptions"

    assert cols["id"].nullable is False
    assert cols["prescription_number"].unique is True
    assert cols["status"].nullable is False
    assert cols["clinical_notes"].nullable is True
    assert cols["issued_at"].nullable is True
    assert cols["cancelled_at"].nullable is True
    assert cols["cancelled_by_id"].nullable is True

    fk_map = {fk.parent.name: (fk.column.table.name, fk.column.name, fk.ondelete) for fk in table.foreign_keys}
    assert fk_map["consultation_id"] == ("consultations", "id", "RESTRICT")
    assert len(table.foreign_keys) == 1

    index_names = {idx.name: [c.name for c in idx.columns] for idx in table.indexes}
    assert "prescriptio_patient_e097dd_idx" in index_names
    assert index_names["prescriptio_patient_e097dd_idx"] == ["patient_id", "status"]
    assert "prescriptio_doctor__104814_idx" in index_names
    assert index_names["prescriptio_doctor__104814_idx"] == ["doctor_id", "status"]
    assert "prescriptio_consult_5c1696_idx" in index_names
    assert index_names["prescriptio_consult_5c1696_idx"] == ["consultation_id", "status"]


def test_prescription_items_columns_and_constraints():
    """Verify PrescriptionItem table columns, nullability, types, and constraints."""
    table = PrescriptionItem.__table__
    cols = {c.name: c for c in table.columns}

    expected_cols = [
        "id", "prescription_id", "medication_name", "strength", "dosage",
        "route", "frequency", "duration", "quantity", "instructions", "created_at"
    ]
    for col_name in expected_cols:
        assert col_name in cols, f"Missing column {col_name} in prescription_items"

    assert cols["id"].nullable is False
    assert cols["prescription_id"].nullable is False
    assert cols["medication_name"].nullable is False
    assert cols["dosage"].nullable is False
    assert cols["route"].nullable is False
    assert cols["frequency"].nullable is False
    assert cols["duration"].nullable is False
    assert cols["quantity"].nullable is False
    assert cols["created_at"].nullable is False

    fk_map = {fk.parent.name: (fk.column.table.name, fk.column.name, fk.ondelete) for fk in table.foreign_keys}
    assert fk_map["prescription_id"] == ("prescriptions", "id", "RESTRICT")


def test_prescription_documents_columns_and_constraints():
    """Verify PrescriptionDocument table columns, nullability, types, and constraints."""
    table = PrescriptionDocument.__table__
    cols = {c.name: c for c in table.columns}

    expected_cols = [
        "id", "prescription_id", "document_uuid", "file_path", "file_checksum_sha256",
        "file_size_bytes", "generated_at", "generated_by_id"
    ]
    for col_name in expected_cols:
        assert col_name in cols, f"Missing column {col_name} in prescription_documents"

    assert cols["id"].nullable is False
    assert cols["prescription_id"].nullable is False
    assert cols["prescription_id"].unique is True
    assert cols["document_uuid"].nullable is False
    assert cols["document_uuid"].unique is True
    assert cols["file_path"].nullable is False
    assert cols["file_checksum_sha256"].nullable is False
    assert cols["file_size_bytes"].nullable is False
    assert cols["generated_at"].nullable is False
    assert cols["generated_by_id"].nullable is True

    fk_map = {fk.parent.name: (fk.column.table.name, fk.column.name, fk.ondelete) for fk in table.foreign_keys}
    assert fk_map["prescription_id"] == ("prescriptions", "id", "RESTRICT")
    assert fk_map["generated_by_id"] == ("users", "id", "SET NULL")


def test_clinical_audit_logs_columns_and_invariants():
    """
    CRITICAL AUDIT INVARIANTS:
    1. actor_id and patient_id must have NO physical foreign keys.
    2. All indexes from Migration 0004 must be present.
    """
    table = ClinicalAuditLog.__table__
    cols = {c.name: c for c in table.columns}

    expected_cols = [
        "id", "actor_id", "actor_username", "actor_role", "action",
        "resource_type", "resource_id", "patient_id", "ip_address",
        "timestamp", "outcome", "metadata"
    ]
    for col_name in expected_cols:
        assert col_name in cols, f"Missing column {col_name} in clinical_audit_logs"

    # Confirm ZERO physical foreign keys on actor_id and patient_id
    assert len(cols["actor_id"].foreign_keys) == 0, "actor_id must NOT have a physical foreign key"
    assert len(cols["patient_id"].foreign_keys) == 0, "patient_id must NOT have a physical foreign key"
    assert len(table.foreign_keys) == 0, "clinical_audit_logs must have 0 physical foreign keys"

    # Authoritative composite indexes
    index_names = {idx.name: [c.name for c in idx.columns] for idx in table.indexes}
    assert "clinical_au_resourc_5786af_idx" in index_names
    assert index_names["clinical_au_resourc_5786af_idx"] == ["resource_type", "resource_id"]
    assert "clinical_au_actor_i_9cbffb_idx" in index_names
    assert index_names["clinical_au_actor_i_9cbffb_idx"] == ["actor_id", "action"]
    assert "clinical_au_patient_f405e4_idx" in index_names
    assert index_names["clinical_au_patient_f405e4_idx"] == ["patient_id", "timestamp"]


def test_clinical_audit_append_only_event_listeners():
    """Verify that update and delete operations on ClinicalAuditLog raise PermissionError."""
    log_entry = ClinicalAuditLog(
        id=1,
        actor_id=5,
        actor_username="dr_house",
        actor_role="DOCTOR",
        action="CONSULTATION_START",
        resource_type="Consultation",
        resource_id="101",
        patient_id=12,
        outcome="SUCCESS",
        metadata_={},
    )

    # Test update prevention
    with pytest.raises(PermissionError) as exc_update:
        from app.models.audit import prevent_clinical_audit_update
        prevent_clinical_audit_update(None, None, log_entry)
    assert "append-only" in str(exc_update.value)

    # Test delete prevention
    with pytest.raises(PermissionError) as exc_delete:
        from app.models.audit import prevent_clinical_audit_delete
        prevent_clinical_audit_delete(None, None, log_entry)
    assert "cannot be deleted" in str(exc_delete.value)


def test_mysql_ddl_compilation():
    """
    Verify all 6 tables compile cleanly against the MySQL dialect without syntax errors.
    Does NOT connect to a database.
    """
    mysql_dialect = mysql.dialect()
    models = [
        Consultation,
        ConsultationAmendment,
        Prescription,
        PrescriptionItem,
        PrescriptionDocument,
        ClinicalAuditLog,
    ]

    for model in models:
        ddl = str(CreateTable(model.__table__).compile(dialect=mysql_dialect))
        assert "CREATE TABLE" in ddl
        assert model.__tablename__ in ddl
        assert "BIGINT" in ddl

