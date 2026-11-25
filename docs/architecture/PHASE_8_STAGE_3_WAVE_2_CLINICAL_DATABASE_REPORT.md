# Phase 8 Stage 3 — Wave 2B: Clinical Service Database Migration Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_WAVE_2_CLINICAL_DATABASE_REPORT.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Service:** Clinical Service (Port 8004)  
**Target Schema:** `mediconnect_clinical_service_test` on `127.0.0.1:3307`  
**Runtime User:** `mediconnect_clinical_runtime` (DML only)  
**Migrator User:** `mediconnect_clinical_migrator` (DDL + DML)  
**Git Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Executive Summary

Phase 8 Stage 3 Wave 2B successfully isolated the **Clinical Service** database on MySQL 8.4 LTS (`127.0.0.1:3307`). The service operates against its dedicated schema `mediconnect_clinical_service_test` using dual least-privilege credentials (`mediconnect_clinical_runtime` for application DML and `mediconnect_clinical_migrator` for schema migrations).

All 6 core domain tables, internal foreign key cascades, consultation lifecycle states, idempotent consultation creation (`UNIQUE (appointment_id)`), SHA-256 prescription document verification, and append-only audit logging were migrated and empirically validated.

$$\mathbf{WAVE \ 2B \ VERDICT: \quad PASS}$$

---

## 2. Dedicated Schema & Dual-Account Security Architecture

### 2.1 Database Provisioning
- **Database:** `mediconnect_clinical_service_test`
- **Engine:** InnoDB
- **Character Set:** `utf8mb4`
- **Collation:** `utf8mb4_unicode_ci`
- **Host Binding:** `127.0.0.1:3307` (`mediconnect-mysql84-test`)

### 2.2 Dual Least-Privilege Database Accounts
The Clinical Service enforces credential-level separation:

1. **Migrator Account (`mediconnect_clinical_migrator`):**
   - Granted full DDL and DML privileges (`ALL PRIVILEGES`) scoped strictly to `mediconnect_clinical_service_test.*`.
   - Used exclusively for migration execution.

2. **Runtime Account (`mediconnect_clinical_runtime`):**
   - Granted strictly DML privileges: `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_clinical_service_test.*`.
   - Zero DDL privileges (`CREATE`, `ALTER`, `DROP`, `TRUNCATE` are denied).
   - Zero privileges on any other database.

```sql
-- DDL Migrator Account
CREATE USER IF NOT EXISTS 'mediconnect_clinical_migrator'@'%' IDENTIFIED BY 'ClinMigratorPass2026!';
GRANT ALL PRIVILEGES ON `mediconnect_clinical_service_test`.* TO 'mediconnect_clinical_migrator'@'%';

-- Runtime Application Account (DML Only)
CREATE USER IF NOT EXISTS 'mediconnect_clinical_runtime'@'%' IDENTIFIED BY 'ClinRuntimePass2026!';
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect_clinical_service_test`.* TO 'mediconnect_clinical_runtime'@'%';

FLUSH PRIVILEGES;
```

---

## 3. Schema Architecture & Table Inventory

The Clinical Service schema consists of 6 service-owned domain tables plus 1 migration tracking table:

| Table Name | Purpose | Primary Key | Key Foreign Keys & Constraints |
| :--- | :--- | :--- | :--- |
| `consultations` | Patient clinical encounter record | `id` (BIGINT AUTO_INCREMENT) | `uq_consult_appointment` (`appointment_id` UNIQUE), `idx_consult_patient` (`patient_id`), `idx_consult_doctor` (`doctor_id`) |
| `consultation_amendments` | Addenda / corrections to completed consultations | `id` (BIGINT AUTO_INCREMENT) | `fk_amend_consultation` $\rightarrow$ `consultations(id)` ON DELETE RESTRICT |
| `prescriptions` | Medical prescription header | `id` (BIGINT AUTO_INCREMENT) | `fk_rx_consultation` $\rightarrow$ `consultations(id)` ON DELETE RESTRICT, `uq_rx_number` (`prescription_number` UNIQUE) |
| `prescription_items` | Individual prescribed medications and dosages | `id` (BIGINT AUTO_INCREMENT) | `fk_item_prescription` $\rightarrow$ `prescriptions(id)` ON DELETE CASCADE |
| `prescription_documents` | Generated PDF document metadata & SHA-256 hash | `id` (BIGINT AUTO_INCREMENT) | `fk_doc_prescription` $\rightarrow$ `prescriptions(id)` ON DELETE CASCADE |
| `clinical_audit_logs` | Append-only clinical event audit ledger | `id` (BIGINT AUTO_INCREMENT) | `idx_audit_actor` (`actor_id`), `idx_audit_patient` (`patient_id`), `idx_audit_created` (`created_at`) |
| `schema_migrations` | Migration version tracking | `version` (VARCHAR(128)) | Primary Key (`version`) |

---

## 4. Internal Foreign Keys vs External Decoupling

### 4.1 Internal Foreign Keys (Preserved & Enforced)
Within the Clinical Service boundary, referential integrity is strictly maintained via 4 InnoDB foreign keys:
1. `consultation_amendments.consultation_id` $\longrightarrow$ `consultations.id` (ON DELETE RESTRICT - prevents deletion of consultation if amendments exist)
2. `prescriptions.consultation_id` $\longrightarrow$ `consultations.id` (ON DELETE RESTRICT - protects legal prescription records from deletion)
3. `prescription_items.prescription_id` $\longrightarrow$ `prescriptions.id` (ON DELETE CASCADE)
4. `prescription_documents.prescription_id` $\longrightarrow$ `prescriptions.id` (ON DELETE CASCADE)

### 4.2 External References (Decoupled Logical IDs)
All references to entities outside the Clinical bounded context are stored as unconstrained scalar values:
- **`appointment_id`:** Logical reference to Appointment Service (`appointments.id`). Enforced as `BIGINT NOT NULL UNIQUE` to guarantee exactly one consultation per appointment.
- **`patient_id`:** Logical reference to Patient & Provider Service (`patient_profiles.id`). Stored as `BIGINT NOT NULL`.
- **`doctor_id`:** Logical reference to Patient & Provider Service (`doctor_profiles.id`). Stored as `BIGINT NOT NULL`.
- **`actor_id`:** Logical reference to Identity Service (`users.id`). Stored as `BIGINT NOT NULL`.
- **Zero External Foreign Keys:** Zero constraints cross database boundaries.

---

## 5. Clinical Safety & Integrity Controls

### 5.1 Idempotent Consultation Creation
Under concurrent client requests, duplicate consultation creation for the same appointment is prevented at the database engine level via the `UNIQUE KEY uq_consult_appointment (appointment_id)`. Attempted duplicate inserts immediately raise MySQL Error 1062 (`Duplicate entry`), which the API translates into a safe idempotent response.

### 5.2 Prescription Document Cryptographic Integrity
Generated prescription PDF documents store a cryptographic SHA-256 hash in `prescription_documents.sha256_hash` (CHAR(64) NOT NULL). Any tampering with the stored document or mismatch in file content is detected during verification.

### 5.3 Append-Only Clinical Audit Log
The `clinical_audit_logs` table maintains a tamper-resistant record of all clinical actions (`PRESCRIPTION_ISSUE`, `CONSULTATION_AMEND`, `CONSULTATION_COMPLETE`). It records the actor ID, username, role, action, resource type/ID, patient ID, client IP address, outcome, timestamp, and JSON metadata.

---

## 6. Empirical Test Validation

The Clinical Service integration test suite (`scratch/validate_wave2_clinical_mysql.py`) executed 12 test scenarios against `mediconnect_clinical_service_test` using `mediconnect_clinical_runtime`:
1. **TEST 1:** Consultation creation with logical IDs (`status = IN_PROGRESS`).
2. **TEST 2:** Idempotent consultation creation verified (`UNIQUE (appointment_id)` correctly rejected duplicates).
3. **TEST 3:** Consultation completion lifecycle transition (`COMPLETED` with `completed_at` timestamp).
4. **TEST 4:** Consultation Amendment creation linked to consultation via internal FK.
5. **TEST 5:** Prescription drafting (`DRAFT` with unique prescription number).
6. **TEST 6:** Prescription items added via cascading foreign key.
7. **TEST 7:** Prescription issuance lifecycle transition (`ISSUED` with `issued_at` timestamp).
8. **TEST 8:** Prescription PDF document registration with SHA-256 integrity hash verification.
9. **TEST 9:** Prescription cancellation workflow with reason and audit metadata.
10. **TEST 10:** Append-only clinical audit log insertion and retrieval.
11. **TEST 11:** Transaction rollback integrity verified on simulated mid-operation failure.
12. **TEST 12:** Least-privilege DDL denial (`DROP TABLE` denied with Error 1142).

**Clinical Service Test Result:** 12 / 12 Passed (100%).

