# Phase 8 Stage 3 — Wave 2: Schema Migration & DDL Validation Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_WAVE_2_MIGRATION_VALIDATION.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Databases Covered:** `mediconnect_appointment_service_test`, `mediconnect_clinical_service_test` on `127.0.0.1:3307`  
**Git Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Executive Summary

This report documents the validation of DDL statements, strict SQL mode compliance, index performance designs, and character encodings for the Wave 2 database migrations on MySQL 8.4 LTS.

Both services use dedicated Python-driven migration runners (`scratch/migrate_wave2_appointment.py` and `scratch/migrate_wave2_clinical.py`) executing under dedicated migrator credentials (`mediconnect_appointment_migrator` and `mediconnect_clinical_migrator`).

$$\mathbf{MIGRATION \ VALIDATION \ VERDICT: \quad PASS}$$

---

## 2. Character Set, Collation, and Storage Engine Standards

In strict accordance with the MediConnect MySQL 8.4 Baseline Standards:
- **Default Character Set:** `utf8mb4` (Full 4-byte UTF-8 support for unicode clinical notes, international names, and emojis).
- **Default Collation:** `utf8mb4_unicode_ci` (Accurate UCA-compliant multilingual collation).
- **Storage Engine:** `InnoDB` across all tables, ensuring ACID compliance, row-level locking, and foreign key enforcement.

---

## 3. Strict SQL Mode & Data Type Safeguards

MySQL 8.4 LTS enforces `STRICT_TRANS_TABLES` by default. Under strict mode:
1. **Implicit Defaults Prohibited on Text Columns:**
   Columns of type `TEXT`, `MEDIUMTEXT`, or `LONGTEXT` cannot have default values in MySQL 8.4. In earlier iterations, columns defined as `TEXT NOT NULL` without a default failed with MySQL Error 1364 (`Field '...' doesn't have a default value`) when inserts omitted them.
   **Remediation Applied:** All optional descriptive fields (`reason_for_visit`, `cancellation_reason`, `examination_notes`, `diagnosis`, `treatment_plan`, `clinical_notes`, `instructions`) are explicitly defined as `TEXT NULL`.
2. **Microsecond Precision for Timestamps:**
   Audit and state-transition timestamp columns use `DATETIME(6)` or `TIMESTAMP(6)` with `CURRENT_TIMESTAMP(6)` defaults to prevent clock-resolution collisions during sub-millisecond concurrent updates.

---

## 4. DDL Specification: Appointment Service

The Appointment Service migration executes the following DDL sequence:

```sql
-- 1. Doctor Schedules
CREATE TABLE IF NOT EXISTS doctor_schedules (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    doctor_id BIGINT NOT NULL,
    weekday TINYINT NOT NULL COMMENT '0=Monday, 6=Sunday',
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    slot_duration_minutes INT NOT NULL DEFAULT 30,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    INDEX idx_sched_doctor (doctor_id, weekday),
    INDEX idx_sched_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Doctor Breaks
CREATE TABLE IF NOT EXISTS doctor_breaks (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    doctor_id BIGINT NOT NULL,
    weekday TINYINT NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    description VARCHAR(255) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX idx_break_doctor (doctor_id, weekday)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Doctor Holidays
CREATE TABLE IF NOT EXISTS doctor_holidays (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    doctor_id BIGINT NOT NULL,
    holiday_date DATE NOT NULL,
    description VARCHAR(255) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_doctor_holiday (doctor_id, holiday_date),
    INDEX idx_holiday_date (holiday_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Doctor Unavailable Periods
CREATE TABLE IF NOT EXISTS doctor_unavailable_periods (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    doctor_id BIGINT NOT NULL,
    start_datetime DATETIME(6) NOT NULL,
    end_datetime DATETIME(6) NOT NULL,
    reason VARCHAR(255) NULL,
    created_by_id BIGINT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX idx_unavail_doctor (doctor_id, start_datetime, end_datetime)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Appointments Table
CREATE TABLE IF NOT EXISTS appointments (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    patient_id BIGINT NOT NULL,
    doctor_id BIGINT NOT NULL,
    appointment_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    appointment_type VARCHAR(32) NOT NULL DEFAULT 'IN_PERSON',
    status VARCHAR(32) NOT NULL DEFAULT 'CONFIRMED',
    reason_for_visit TEXT NULL,
    cancellation_reason TEXT NULL,
    cancelled_at TIMESTAMP(6) NULL,
    cancelled_by_id BIGINT NULL,
    created_by_id BIGINT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    INDEX idx_appt_doctor_slot (doctor_id, appointment_date, start_time),
    INDEX idx_appt_patient (patient_id, appointment_date),
    INDEX idx_appt_status (status),
    INDEX idx_appt_date (appointment_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Schema Migrations Tracker
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(128) PRIMARY KEY,
    applied_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

## 5. DDL Specification: Clinical Service

The Clinical Service migration executes the following DDL sequence:

```sql
-- 1. Consultations
CREATE TABLE IF NOT EXISTS consultations (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    appointment_id BIGINT NOT NULL,
    patient_id BIGINT NOT NULL,
    doctor_id BIGINT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'IN_PROGRESS',
    chief_complaint TEXT NOT NULL,
    examination_notes TEXT NULL,
    diagnosis TEXT NULL,
    treatment_plan TEXT NULL,
    completed_at TIMESTAMP(6) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_consult_appointment (appointment_id),
    INDEX idx_consult_patient (patient_id),
    INDEX idx_consult_doctor (doctor_id),
    INDEX idx_consult_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Consultation Amendments
CREATE TABLE IF NOT EXISTS consultation_amendments (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    consultation_id BIGINT NOT NULL,
    amendment_notes TEXT NOT NULL,
    reason VARCHAR(255) NOT NULL,
    amended_by_id BIGINT NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    CONSTRAINT fk_amend_consultation FOREIGN KEY (consultation_id) REFERENCES consultations(id) ON DELETE CASCADE,
    INDEX idx_amend_consultation (consultation_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Prescriptions
CREATE TABLE IF NOT EXISTS prescriptions (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    consultation_id BIGINT NOT NULL,
    patient_id BIGINT NOT NULL,
    doctor_id BIGINT NOT NULL,
    prescription_number VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
    clinical_notes TEXT NULL,
    issued_at TIMESTAMP(6) NULL,
    cancelled_at TIMESTAMP(6) NULL,
    cancellation_reason TEXT NULL,
    cancelled_by_id BIGINT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uq_rx_number (prescription_number),
    CONSTRAINT fk_rx_consultation FOREIGN KEY (consultation_id) REFERENCES consultations(id) ON DELETE CASCADE,
    INDEX idx_rx_patient (patient_id),
    INDEX idx_rx_doctor (doctor_id),
    INDEX idx_rx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Prescription Items
CREATE TABLE IF NOT EXISTS prescription_items (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    prescription_id BIGINT NOT NULL,
    medication_name VARCHAR(255) NOT NULL,
    dosage VARCHAR(128) NOT NULL,
    frequency VARCHAR(128) NOT NULL,
    duration VARCHAR(128) NOT NULL,
    instructions TEXT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    CONSTRAINT fk_item_prescription FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE,
    INDEX idx_item_rx (prescription_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Prescription Documents
CREATE TABLE IF NOT EXISTS prescription_documents (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    prescription_id BIGINT NOT NULL,
    file_path VARCHAR(512) NOT NULL,
    file_size INT NOT NULL,
    sha256_hash CHAR(64) NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    CONSTRAINT fk_doc_prescription FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE,
    INDEX idx_doc_rx (prescription_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Clinical Audit Logs
CREATE TABLE IF NOT EXISTS clinical_audit_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT NOT NULL,
    actor_username VARCHAR(150) NOT NULL,
    actor_role VARCHAR(64) NOT NULL,
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(64) NOT NULL,
    resource_id VARCHAR(64) NOT NULL,
    patient_id BIGINT NOT NULL,
    ip_address VARCHAR(45) NULL,
    outcome VARCHAR(32) NOT NULL,
    metadata JSON NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX idx_audit_actor (actor_id),
    INDEX idx_audit_patient (patient_id),
    INDEX idx_audit_action (action),
    INDEX idx_audit_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Schema Migrations Tracker
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(128) PRIMARY KEY,
    applied_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

## 6. Migration Version Tracking

Both databases record migration version `0001_initial_appointment_tables` and `0001_initial_clinical_tables` in their respective `schema_migrations` tables upon execution. Migration runners verify the tracker table before applying statements, ensuring strict idempotency.

