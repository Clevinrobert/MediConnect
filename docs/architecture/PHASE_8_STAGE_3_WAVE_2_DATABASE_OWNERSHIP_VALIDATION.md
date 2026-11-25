# Phase 8 Stage 3 — Wave 2: Database Ownership and Decoupling Validation

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_WAVE_2_DATABASE_OWNERSHIP_VALIDATION.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Scope:** Bounded Context Validation for Appointment Service (Port 8003) & Clinical Service (Port 8004)  
**Git Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Objective & Architectural Principles

The primary mandate of Wave 2 is the complete physical and logical separation of the **Appointment Service** and **Clinical Service** databases. Under the Database-per-Service pattern, each microservice must:
1. Own its schema exclusively.
2. Store its own state in an isolated database.
3. Access foreign data exclusively through well-defined service APIs, never via direct database reads or cross-database queries.
4. Eliminate all cross-database physical foreign keys, replacing them with unconstrained logical identifiers.
5. Enforce isolation at the database credential level via least-privilege runtime grants.

---

## 2. Table Ownership Matrix

The table ownership distribution for Wave 2 services is strictly disjoint:

| Database | Service Owner | Owned Tables (Full Inventory) | Unowned / Forbidden Tables |
| :--- | :--- | :--- | :--- |
| `mediconnect_appointment_service_test` | **Appointment Service** (Port 8003) | `doctor_schedules`<br>`doctor_breaks`<br>`doctor_holidays`<br>`doctor_unavailable_periods`<br>`appointments`<br>`schema_migrations` | Any clinical tables (`consultations`, `prescriptions`, etc.)<br>Any patient/doctor tables (`doctor_profiles`, etc.)<br>Any user tables (`users`, `roles`) |
| `mediconnect_clinical_service_test` | **Clinical Service** (Port 8004) | `consultations`<br>`consultation_amendments`<br>`prescriptions`<br>`prescription_items`<br>`prescription_documents`<br>`clinical_audit_logs`<br>`schema_migrations` | Any appointment tables (`appointments`, etc.)<br>Any patient/doctor tables (`doctor_profiles`, etc.)<br>Any user tables (`users`, `roles`) |

**Total Owned Tables:**
- Appointment Service: 5 domain tables + 1 tracking table.
- Clinical Service: 6 domain tables + 1 tracking table.
- Shared Tables: **0**.

---

## 3. Physical Foreign Key Decoupling Verification

### 3.1 Appointment Service Boundary
In the legacy monolithic architecture, appointment tables held direct physical foreign keys to `patient_profiles` and `doctor_profiles`. In Wave 2:
- `appointments.patient_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `appointments.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `appointments.created_by_id` $\longrightarrow$ Defined as `BIGINT NULL` (No FK constraint).
- `appointments.cancelled_by_id` $\longrightarrow$ Defined as `BIGINT NULL` (No FK constraint).
- `doctor_schedules.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `doctor_breaks.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `doctor_holidays.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `doctor_unavailable_periods.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).

### 3.2 Clinical Service Boundary
Similarly, clinical encounters reference appointments, patients, and doctors:
- `consultations.appointment_id` $\longrightarrow$ Defined as `BIGINT NOT NULL UNIQUE` (No FK constraint to appointments).
- `consultations.patient_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint to patient_profiles).
- `consultations.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint to doctor_profiles).
- `consultation_amendments.amended_by_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint to users).
- `prescriptions.patient_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `prescriptions.doctor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).
- `prescriptions.cancelled_by_id` $\longrightarrow$ Defined as `BIGINT NULL` (No FK constraint).
- `clinical_audit_logs.actor_id` $\longrightarrow$ Defined as `BIGINT NOT NULL` (No FK constraint).

### 3.3 Internal Referential Integrity Preserved
While cross-boundary foreign keys were eliminated, internal foreign keys between clinical parent-child entities were strictly retained:
- `consultation_amendments` $\rightarrow$ `consultations(id)`
- `prescriptions` $\rightarrow$ `consultations(id)`
- `prescription_items` $\rightarrow$ `prescriptions(id)`
- `prescription_documents` $\rightarrow$ `prescriptions(id)`

---

## 4. Inter-Service Communication via Internal API

Because the Clinical Service does not possess database-level access to `mediconnect_appointment_service_test`, it cannot execute `UPDATE appointments SET status = ...` directly.

Instead, synchronization occurs via the secure internal service endpoint:
```
POST /api/v1/internal/appointments/{appointment_id}/clinical-status
Host: appointment-service:8003
Header: X-Internal-Service-Key: <SECRET_KEY>
Content-Type: application/json

{
    "status": "COMPLETED",
    "doctor_id": 102
}
```

### 4.1 Authentication Security
- Protected by constant-time string comparison (`hmac.compare_digest`) against `settings.SECRET_KEY`.
- Unauthenticated requests or invalid keys receive an immediate `401 Unauthorized` / `403 Forbidden` response.
- Tested and verified in Scenario 2 of `scratch/validate_wave2_cross_service.py`.

---

## 5. Mutual Grant Isolation Verification

To guarantee that application code cannot accidentally execute cross-database joins, MySQL least-privilege grants were audited empirically:

1. **Attempted Clinical Access to Appointment DB:**
   ```sql
   -- User: mediconnect_clinical_runtime
   SELECT * FROM mediconnect_appointment_service_test.appointments;
   ```
   **Result:** `pymysql.err.OperationalError: (1142, "SELECT command denied to user 'mediconnect_clinical_runtime'@'172.21.0.1' for table 'appointments'")` $\rightarrow$ **BLOCKED**.

2. **Attempted Appointment Access to Clinical DB:**
   ```sql
   -- User: mediconnect_appointment_runtime
   SELECT * FROM mediconnect_clinical_service_test.consultations;
   ```
   **Result:** `pymysql.err.OperationalError: (1142, "SELECT command denied to user 'mediconnect_appointment_runtime'@'172.21.0.1' for table 'consultations'")` $\rightarrow$ **BLOCKED**.

$$\mathbf{OWNERSHIP \ & \ DECOUPLING \ VERDICT: \quad PASS}$$

