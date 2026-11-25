# MediConnect — Phase 6A: Clinical Service Database Mapping Specification

**Document Reference:** `docs/architecture/CLINICAL_SERVICE_DATABASE_MAPPING.md`  
**Date:** November 23, 2026  
**Status:** **SPECIFICATION COMPLETE (READ-ONLY INSPECTION)**  
**Target Migration Phase:** Phase 6 (Clinical Service Extraction)  
**Author:** Senior Database Engineer & Microservices Architect  

---

## 1. Executive Summary

This specification establishes the byte-for-byte database schema mapping between the original Django ORM models, the authoritative MySQL DDL migrations (`0004_add_clinical_consultations_prescriptions_audit.py` and `0005_add_clinical_audit_triggers.py`), and the target SQLAlchemy 2.0 models for the extracted **Clinical Service** (Port 8004).

The Clinical Service assumes authoritative write ownership over exactly six database tables:
1. `consultations`
2. `consultation_amendments`
3. `prescriptions`
4. `prescription_items`
5. `prescription_documents`
6. `clinical_audit_logs`

---

## 2. Table-by-Table Schema Specification

### 2.1 Table: `consultations`
Represents the clinical encounter between an assigned Doctor and Patient for an Appointment.

- **Django Model:** `apps.core.models.Consultation` (`models.py:484`)
- **Table Name:** `consultations`
- **Migration Origin:** `0004_add_clinical_consultations_prescriptions_audit.py:47-69`

| Column Name | Django Model Field | MySQL Data Type | Nullable | Default | Constraints & Indexes | Description |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `BigAutoField` | `BIGINT AUTO_INCREMENT` | No | — | `PRIMARY KEY` | Unique encounter ID |
| `appointment_id` | `OneToOneField(Appointment)` | `BIGINT` | No | — | `UNIQUE`, `FK -> appointments(id) ON DELETE RESTRICT` | 1:1 link to appointment |
| `patient_id` | `ForeignKey(PatientProfile)` | `BIGINT` | No | — | `INDEX`, `FK -> patient_profiles(id) ON DELETE RESTRICT` | Attending patient |
| `doctor_id` | `ForeignKey(DoctorProfile)` | `BIGINT` | No | — | `INDEX`, `FK -> doctor_profiles(id) ON DELETE RESTRICT` | Treating doctor |
| `status` | `CharField(max_length=20)` | `VARCHAR(20)` | No | `'IN_PROGRESS'` | `INDEX` | `IN_PROGRESS`, `COMPLETED` |
| `chief_complaint` | `TextField` | `LONGTEXT` | No | `''` | — | Patient complaint |
| `examination_notes`| `TextField` | `LONGTEXT` | No | `''` | — | Clinical observations |
| `diagnosis` | `TextField` | `LONGTEXT` | No | `''` | — | Diagnostic assessment |
| `treatment_plan` | `TextField` | `LONGTEXT` | No | `''` | — | Care & therapy plan |
| `started_at` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | — | Encounter start |
| `completed_at` | `DateTimeField(null=True)` | `DATETIME(6)` | Yes | `NULL` | — | Finalization timestamp |
| `created_at` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | — | Record creation |
| `updated_at` | `DateTimeField(auto_now)` | `DATETIME(6)` | No | Current timestamp | — | Last modification |

**Indexes & Constraints:**
- `PRIMARY KEY (id)`
- `UNIQUE KEY uq_consultation_appointment (appointment_id)`
- `INDEX consultatio_doctor__fd2d75_idx (doctor_id, status)`
- `INDEX consultatio_patient_45acff_idx (patient_id, status)`
- `INDEX consultatio_status_8d0655_idx (status, completed_at)`

---

### 2.2 Table: `consultation_amendments`
Auditable, append-only addendum to a completed consultation. Preserves original notes from being silently overwritten.

- **Django Model:** `apps.core.models.ConsultationAmendment` (`models.py:541`)
- **Table Name:** `consultation_amendments`
- **Migration Origin:** `0004_add_clinical_consultations_prescriptions_audit.py:70-86`

| Column Name | Django Model Field | MySQL Data Type | Nullable | Default | Constraints & Indexes | Description |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `BigAutoField` | `BIGINT AUTO_INCREMENT` | No | — | `PRIMARY KEY` | Unique amendment ID |
| `consultation_id` | `ForeignKey(Consultation)` | `BIGINT` | No | — | `INDEX`, `FK -> consultations(id) ON DELETE RESTRICT` | Owning consultation |
| `amended_by_id` | `ForeignKey(User)` | `BIGINT` | No | — | `FK -> users(id) ON DELETE RESTRICT` | Authoring user ID |
| `amendment_note` | `TextField` | `LONGTEXT` | No | — | — | Clinical addendum body |
| `reason` | `CharField(max_length=255)` | `VARCHAR(255)` | No | — | — | Reason for amendment |
| `created_at` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | `INDEX` | Timestamp of addendum |

**Indexes & Constraints:**
- `PRIMARY KEY (id)`
- `INDEX consultatio_consult_81bab5_idx (consultation_id, created_at)`

---

### 2.3 Table: `prescriptions`
Electronic medical prescription issued by a Doctor during a Consultation.

- **Django Model:** `apps.core.models.Prescription` (`models.py:574`)
- **Table Name:** `prescriptions`
- **Migration Origin:** `0004_add_clinical_consultations_prescriptions_audit.py:87-110`

| Column Name | Django Model Field | MySQL Data Type | Nullable | Default | Constraints & Indexes | Description |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `BigAutoField` | `BIGINT AUTO_INCREMENT` | No | — | `PRIMARY KEY` | Unique prescription ID |
| `consultation_id` | `ForeignKey(Consultation)` | `BIGINT` | No | — | `INDEX`, `FK -> consultations(id) ON DELETE RESTRICT` | Associated encounter |
| `patient_id` | `ForeignKey(PatientProfile)` | `BIGINT` | No | — | `INDEX`, `FK -> patient_profiles(id) ON DELETE RESTRICT` | Prescribed patient |
| `doctor_id` | `ForeignKey(DoctorProfile)` | `BIGINT` | No | — | `INDEX`, `FK -> doctor_profiles(id) ON DELETE RESTRICT` | Prescribing doctor |
| `prescription_number`| `CharField(max_length=64)` | `VARCHAR(64)` | No | — | `UNIQUE`, `INDEX` | E.g. `RX-20261123-1A2B3C4D` |
| `status` | `CharField(max_length=20)` | `VARCHAR(20)` | No | `'DRAFT'` | `INDEX` | `DRAFT`, `ISSUED`, `CANCELLED` |
| `clinical_notes` | `TextField` | `LONGTEXT` | No | `''` | — | General instructions |
| `issued_at` | `DateTimeField(null=True)` | `DATETIME(6)` | Yes | `NULL` | — | Official issuance time |
| `cancellation_reason`| `TextField` | `LONGTEXT` | No | `''` | — | Reason if cancelled |
| `cancelled_at` | `DateTimeField(null=True)` | `DATETIME(6)` | Yes | `NULL` | — | Cancellation timestamp |
| `cancelled_by_id` | `ForeignKey(User, null=True)`| `BIGINT` | Yes | `NULL` | `FK -> users(id) ON DELETE SET NULL` | User who cancelled |
| `created_at` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | — | Draft creation |
| `updated_at` | `DateTimeField(auto_now)` | `DATETIME(6)` | No | Current timestamp | — | Last update |

**Indexes & Constraints:**
- `PRIMARY KEY (id)`
- `UNIQUE KEY uq_prescription_number (prescription_number)`
- `INDEX prescriptio_patient_e097dd_idx (patient_id, status)`
- `INDEX prescriptio_doctor__104814_idx (doctor_id, status)`
- `INDEX prescriptio_consult_5c1696_idx (consultation_id, status)`

---

### 2.4 Table: `prescription_items`
Individual medication line item prescribed as part of an electronic prescription.

- **Django Model:** `apps.core.models.PrescriptionItem` (`models.py:642`)
- **Table Name:** `prescription_items`
- **Migration Origin:** `0004_add_clinical_consultations_prescriptions_audit.py:130-151`

| Column Name | Django Model Field | MySQL Data Type | Nullable | Default | Constraints & Indexes | Description |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `BigAutoField` | `BIGINT AUTO_INCREMENT` | No | — | `PRIMARY KEY` | Unique line item ID |
| `prescription_id` | `ForeignKey(Prescription)` | `BIGINT` | No | — | `INDEX`, `FK -> prescriptions(id) ON DELETE RESTRICT` | Parent prescription |
| `medication_name` | `CharField(max_length=200)`| `VARCHAR(200)` | No | — | `INDEX` | Drug name (generic/brand)|
| `strength` | `CharField(max_length=100)`| `VARCHAR(100)` | No | `''` | — | E.g. `500mg`, `10mg/ml` |
| `dosage` | `CharField(max_length=100)`| `VARCHAR(100)` | No | — | — | E.g. `1 tablet`, `5 ml` |
| `route` | `CharField(max_length=50)` | `VARCHAR(50)` | No | `'Oral'` | — | Route of administration |
| `frequency` | `CharField(max_length=100)`| `VARCHAR(100)` | No | — | — | E.g. `Twice daily (BID)` |
| `duration` | `CharField(max_length=100)`| `VARCHAR(100)` | No | — | — | E.g. `7 days`, `1 month` |
| `quantity` | `CharField(max_length=50)` | `VARCHAR(50)` | No | — | — | Total quantity dispensed |
| `instructions` | `TextField` | `LONGTEXT` | No | `''` | — | Special intake directions |
| `created_at` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | — | Item creation timestamp |

**Indexes & Constraints:**
- `PRIMARY KEY (id)`
- `INDEX prescription_items_prescription_id_idx (prescription_id)`
- `INDEX prescription_items_medication_name_idx (medication_name)`

---

### 2.5 Table: `prescription_documents`
Generated PDF document metadata and protected filesystem storage tracking.

- **Django Model:** `apps.core.models.PrescriptionDocument` (`models.py:672`)
- **Table Name:** `prescription_documents`
- **Migration Origin:** `0004_add_clinical_consultations_prescriptions_audit.py:111-129`

| Column Name | Django Model Field | MySQL Data Type | Nullable | Default | Constraints & Indexes | Description |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `BigAutoField` | `BIGINT AUTO_INCREMENT` | No | — | `PRIMARY KEY` | Unique document ID |
| `prescription_id` | `OneToOneField(Prescription)`| `BIGINT` | No | — | `UNIQUE`, `FK -> prescriptions(id) ON DELETE RESTRICT` | 1:1 link to prescription |
| `document_uuid` | `UUIDField` | `CHAR(36)` | No | `uuid.uuid4` | `UNIQUE`, `INDEX` | Cryptographic doc UUID |
| `file_path` | `CharField(max_length=500)`| `VARCHAR(500)` | No | — | — | Relative path on storage |
| `file_checksum_sha256`| `CharField(max_length=64)`| `VARCHAR(64)` | No | — | — | SHA-256 integrity hash |
| `file_size_bytes` | `BigIntegerField` | `BIGINT` | No | `0` | — | Exact file size in bytes |
| `generated_at` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | — | Generation timestamp |
| `generated_by_id` | `ForeignKey(User, null=True)`| `BIGINT` | Yes | `NULL` | `FK -> users(id) ON DELETE SET NULL` | Generating user ID |

**Indexes & Constraints:**
- `PRIMARY KEY (id)`
- `UNIQUE KEY uq_prescription_document_prescription (prescription_id)`
- `UNIQUE KEY uq_prescription_document_uuid (document_uuid)`

---

### 2.6 Table: `clinical_audit_logs`
Append-only, immutable clinical audit trail. MySQL triggers block all UPDATE and DELETE operations.

- **Django Model:** `apps.core.models.ClinicalAuditLog` (`models.py:708`)
- **Table Name:** `clinical_audit_logs`
- **Migration Origin:** `0004_add_clinical_consultations_prescriptions_audit.py:22-45` & `0005_add_clinical_audit_triggers.py`

| Column Name | Django Model Field | MySQL Data Type | Nullable | Default | Constraints & Indexes | Description |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `id` | `BigAutoField` | `BIGINT AUTO_INCREMENT` | No | — | `PRIMARY KEY` | Unique audit log ID |
| `actor_id` | `BigIntegerField(null=True)` | `BIGINT` | Yes | `NULL` | `INDEX` | User ID of actor |
| `actor_username` | `CharField(max_length=150)`| `VARCHAR(150)` | No | `''` | — | Username of actor |
| `actor_role` | `CharField(max_length=50)` | `VARCHAR(50)` | No | `''` | — | Role at time of access |
| `action` | `CharField(max_length=64)` | `VARCHAR(64)` | No | — | `INDEX` | E.g. `CONSULTATION_START` |
| `resource_type` | `CharField(max_length=64)` | `VARCHAR(64)` | No | — | `INDEX` | E.g. `Consultation` |
| `resource_id` | `CharField(max_length=128)`| `VARCHAR(128)` | No | — | — | Target entity ID |
| `patient_id` | `BigIntegerField(null=True)` | `BIGINT` | Yes | `NULL` | `INDEX` | Associated patient ID |
| `ip_address` | `GenericIPAddressField(null)`| `VARCHAR(45)` | Yes | `NULL` | — | Client IPv4/IPv6 address |
| `timestamp` | `DateTimeField(auto_now_add)`| `DATETIME(6)` | No | Current timestamp | `INDEX` | Event timestamp |
| `outcome` | `CharField(max_length=20)` | `VARCHAR(20)` | No | `'SUCCESS'` | `INDEX` | `SUCCESS`, `DENIED`, `FAILED` |
| `metadata` | `JSONField` | `JSON` | No | `(dict)` | — | Sanitized metadata JSON |

**Indexes & Constraints:**
- `PRIMARY KEY (id)`
- `INDEX clinical_au_resourc_5786af_idx (resource_type, resource_id)`
- `INDEX clinical_au_actor_i_9cbffb_idx (actor_id, action)`
- `INDEX clinical_au_patient_f405e4_idx (patient_id, timestamp)`
- `INDEX clinical_au_timestamp_idx (timestamp)`

---

## 3. Database Triggers on `clinical_audit_logs`

Migration `0005_add_clinical_audit_triggers.py` defines two immutable database-level triggers on MySQL InnoDB:

```sql
-- 1. Prevent updates to clinical audit logs
CREATE TRIGGER trg_clinical_audit_no_update
BEFORE UPDATE ON clinical_audit_logs
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'ClinicalAuditLog records are append-only and cannot be updated.';
END;

-- 2. Prevent deletions of clinical audit logs
CREATE TRIGGER trg_clinical_audit_no_delete
BEFORE DELETE ON clinical_audit_logs
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'ClinicalAuditLog records are append-only and cannot be deleted.';
END;
```

**Extraction Invariant:** The Clinical Service must never drop or bypass these triggers. Any attempt to execute `UPDATE` or `DELETE` on `clinical_audit_logs` will be rejected by the MySQL engine with SQLSTATE 45000.

---

## 4. Referenced Domain Tables (Read-Only Navigation)

During the transitional shared-database phase, the Clinical Service reads from four external tables owned by other microservices:

1. **`appointments` (Appointment Service):**
   - Referenced by `consultations.appointment_id`.
   - Foreign key uses `ON DELETE RESTRICT`. Appointments cannot be deleted if a consultation exists.
2. **`patient_profiles` (Patient & Provider Service):**
   - Referenced by `consultations.patient_id` and `prescriptions.patient_id`.
   - Foreign key uses `ON DELETE RESTRICT`.
3. **`doctor_profiles` (Patient & Provider Service):**
   - Referenced by `consultations.doctor_id` and `prescriptions.doctor_id`.
   - Foreign key uses `ON DELETE RESTRICT`.
4. **`users` (Identity Service):**
   - Referenced by `consultation_amendments.amended_by_id`, `prescriptions.cancelled_by_id`, and `prescription_documents.generated_by_id`.

---

## 5. Target SQLAlchemy 2.0 Models Blueprint

```python
# Target SQLAlchemy 2.0 models for services/clinical-service/src/models.py
import uuid
from datetime import datetime
from sqlalchemy import (
    Column, BigInteger, Integer, String, Text, DateTime,
    ForeignKey, Index, UniqueConstraint, JSON, func
)
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()

class Consultation(Base):
    __tablename__ = "consultations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    appointment_id = Column(BigInteger, ForeignKey("appointments.id", ondelete="RESTRICT"), unique=True, nullable=False)
    patient_id = Column(BigInteger, ForeignKey("patient_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    status = Column(String(20), default="IN_PROGRESS", nullable=False, index=True)
    chief_complaint = Column(Text, default="", nullable=False)
    examination_notes = Column(Text, default="", nullable=False)
    diagnosis = Column(Text, default="", nullable=False)
    treatment_plan = Column(Text, default="", nullable=False)
    started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    amendments = relationship("ConsultationAmendment", back_populates="consultation")
    prescriptions = relationship("Prescription", back_populates="consultation")

    __table_args__ = (
        Index("consultatio_doctor__fd2d75_idx", "doctor_id", "status"),
        Index("consultatio_patient_45acff_idx", "patient_id", "status"),
        Index("consultatio_status_8d0655_idx", "status", "completed_at"),
    )


class ConsultationAmendment(Base):
    __tablename__ = "consultation_amendments"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    consultation_id = Column(BigInteger, ForeignKey("consultations.id", ondelete="RESTRICT"), nullable=False, index=True)
    amended_by_id = Column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    amendment_note = Column(Text, nullable=False)
    reason = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    consultation = relationship("Consultation", back_populates="amendments")

    __table_args__ = (
        Index("consultatio_consult_81bab5_idx", "consultation_id", "created_at"),
    )


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    consultation_id = Column(BigInteger, ForeignKey("consultations.id", ondelete="RESTRICT"), nullable=False, index=True)
    patient_id = Column(BigInteger, ForeignKey("patient_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    prescription_number = Column(String(64), unique=True, nullable=False, index=True)
    status = Column(String(20), default="DRAFT", nullable=False, index=True)
    clinical_notes = Column(Text, default="", nullable=False)
    issued_at = Column(DateTime(timezone=True), nullable=True)
    cancellation_reason = Column(Text, default="", nullable=False)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_by_id = Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    consultation = relationship("Consultation", back_populates="prescriptions")
    items = relationship("PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan")
    document = relationship("PrescriptionDocument", back_populates="prescription", uselist=False)

    __table_args__ = (
        Index("prescriptio_patient_e097dd_idx", "patient_id", "status"),
        Index("prescriptio_doctor__104814_idx", "doctor_id", "status"),
        Index("prescriptio_consult_5c1696_idx", "consultation_id", "status"),
    )


class PrescriptionItem(Base):
    __tablename__ = "prescription_items"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    prescription_id = Column(BigInteger, ForeignKey("prescriptions.id", ondelete="RESTRICT"), nullable=False, index=True)
    medication_name = Column(String(200), nullable=False, index=True)
    strength = Column(String(100), default="", nullable=False)
    dosage = Column(String(100), nullable=False)
    route = Column(String(50), default="Oral", nullable=False)
    frequency = Column(String(100), nullable=False)
    duration = Column(String(100), nullable=False)
    quantity = Column(String(50), nullable=False)
    instructions = Column(Text, default="", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    prescription = relationship("Prescription", back_populates="items")


class PrescriptionDocument(Base):
    __tablename__ = "prescription_documents"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    prescription_id = Column(BigInteger, ForeignKey("prescriptions.id", ondelete="RESTRICT"), unique=True, nullable=False)
    document_uuid = Column(String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False, index=True)
    file_path = Column(String(500), nullable=False)
    file_checksum_sha256 = Column(String(64), nullable=False)
    file_size_bytes = Column(BigInteger, default=0, nullable=False)
    generated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    generated_by_id = Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    prescription = relationship("Prescription", back_populates="document")


class ClinicalAuditLog(Base):
    __tablename__ = "clinical_audit_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    actor_id = Column(BigInteger, nullable=True, index=True)
    actor_username = Column(String(150), default="", nullable=False)
    actor_role = Column(String(50), default="", nullable=False)
    action = Column(String(64), nullable=False, index=True)
    resource_type = Column(String(64), nullable=False, index=True)
    resource_id = Column(String(128), nullable=False)
    patient_id = Column(BigInteger, nullable=True, index=True)
    ip_address = Column(String(45), nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    outcome = Column(String(20), default="SUCCESS", nullable=False, index=True)
    metadata_json = Column("metadata", JSON, nullable=False)

    __table_args__ = (
        Index("clinical_au_resourc_5786af_idx", "resource_type", "resource_id"),
        Index("clinical_au_actor_i_9cbffb_idx", "actor_id", "action"),
        Index("clinical_au_patient_f405e4_idx", "patient_id", "timestamp"),
    )
```

