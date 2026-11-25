# Phase 8 Stage 3 — Wave 2: Security and Grants Audit Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_WAVE_2_SECURITY_AND_GRANTS_AUDIT.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Application Security Auditor  
**Scope:** MySQL 8.4 User Grants, Least Privilege, Cross-Database Access Boundaries & API Security  
**Git Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Security Architecture & Threat Model

In a distributed microservices healthcare architecture, database security rests on three non-negotiable pillars:
1. **Separation of Runtime and Migrator Privileges:** Applications running in production must never possess DDL capabilities (`DROP TABLE`, `ALTER TABLE`, `TRUNCATE`). A SQL injection or application exploit must not lead to schema destruction or malicious DDL execution.
2. **Database-Level Mutual Isolation:** Even within the same MySQL database instance, a compromised microservice account must not have permission to query, read, or modify tables in another service's database.
3. **Constant-Time Inter-Service API Authentication:** Internal service-to-service endpoints must require cryptographic authentication immune to timing attacks.

---

## 2. Dedicated MySQL User Accounts & Grant Matrix

Wave 2 provisioned four dedicated accounts on `127.0.0.1:3307`:

| Username | Service | Purpose | Allowed Privileges | Database Scope | Host Scope |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `mediconnect_appointment_migrator` | Appointment | DDL / Schema Migrations | `ALL PRIVILEGES` | `mediconnect_appointment_service_test`.* | `%` |
| `mediconnect_appointment_runtime` | Appointment | Application Runtime | `SELECT, INSERT, UPDATE, DELETE` | `mediconnect_appointment_service_test`.* | `%` |
| `mediconnect_clinical_migrator` | Clinical | DDL / Schema Migrations | `ALL PRIVILEGES` | `mediconnect_clinical_service_test`.* | `%` |
| `mediconnect_clinical_runtime` | Clinical | Application Runtime | `SELECT, INSERT, UPDATE, DELETE` | `mediconnect_clinical_service_test`.* | `%` |

---

## 3. Empirical Privilege Audit & Negative Testing

Every security boundary was subjected to empirical negative testing using the test harness:

### 3.1 DDL Denial for Runtime Accounts
Runtime accounts were tested by attempting `DROP TABLE` statements:
- **Appointment Runtime:**
  ```python
  cur.execute("DROP TABLE appointments;")
  ```
  **Observed Error:** `pymysql.err.OperationalError: (1142, "DROP command denied to user 'mediconnect_appointment_runtime'@'172.21.0.1' for table 'appointments'")`
- **Clinical Runtime:**
  ```python
  cur.execute("DROP TABLE consultations;")
  ```
  **Observed Error:** `pymysql.err.OperationalError: (1142, "DROP command denied to user 'mediconnect_clinical_runtime'@'172.21.0.1' for table 'consultations'")`

**Result:** $\mathbf{PASS}$ — Both runtime accounts are strictly prevented from executing DDL.

### 3.2 Cross-Database Isolation Audit
Cross-service query attempts were tested:
- **Clinical Runtime $\rightarrow$ Appointment DB:**
  ```python
  cur.execute("SELECT * FROM mediconnect_appointment_service_test.appointments;")
  ```
  **Observed Error:** `pymysql.err.OperationalError: (1142, "SELECT command denied to user 'mediconnect_clinical_runtime'@'172.21.0.1' for table 'appointments'")`
- **Appointment Runtime $\rightarrow$ Clinical DB:**
  ```python
  cur.execute("SELECT * FROM mediconnect_clinical_service_test.consultations;")
  ```
  **Observed Error:** `pymysql.err.OperationalError: (1142, "SELECT command denied to user 'mediconnect_appointment_runtime'@'172.21.0.1' for table 'consultations'")`

**Result:** $\mathbf{PASS}$ — Zero cross-database access is permitted. Mutual bounded context isolation is enforced by the MySQL engine.

---

## 4. Internal API Authentication Security

Inter-service communication from Clinical Service to Appointment Service relies on `POST /api/v1/internal/appointments/{id}/clinical-status`:
- **Header:** `X-Internal-Service-Key`
- **Verification Method:** `hmac.compare_digest(provided_key, settings.SECRET_KEY)`
- **Timing Attack Resistance:** Using `hmac.compare_digest` ensures constant-time string comparison, mitigating side-channel timing attacks.
- **Negative Testing:** An invalid key (`wrong-secret-key-attempt`) was tested in Scenario 2 of `scratch/validate_wave2_cross_service.py` and immediately rejected.

---

## 5. Protected Environment Protection Audit

During the entire Wave 2 execution:
1. **Cafe POS Container (`cafe-cloud-postgres` on host port 5432):**
   - Untouched and unmodified.
   - Status: Verified running and healthy throughout the wave.
2. **Host MySQL Port 3306:**
   - Zero connections made to port 3306.
   - All MediConnect connections strictly targeted `127.0.0.1:3307`.
3. **Protected Databases on Port 3307:**
   - `mediconnect_integration_test` (Stage 1): Unmodified.
   - `mediconnect_appointment_test` (Stage 1): Unmodified.
   - `mediconnect_billing_test` (Stage 1): Unmodified.
   - `mediconnect_identity_test` (Wave 1): Unmodified.
   - `mediconnect_patient_provider_test` (Wave 1): Unmodified.

$$\mathbf{SECURITY \ & \ GRANTS \ AUDIT \ VERDICT: \quad PASS}$$

