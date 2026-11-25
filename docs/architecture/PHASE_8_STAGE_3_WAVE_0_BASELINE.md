# Phase 8 Stage 3 — Wave 0: Pre-Migration Baseline Discovery Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_WAVE_0_BASELINE.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Repository:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Baseline HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Target Environment:** Isolated MySQL 8.4 LTS on `127.0.0.1:3307` (`mediconnect-mysql84-test`)

---

## 1. Executive Summary & Preflight Verifications

This pre-migration baseline report captures the full technical, architectural, and environmental baseline of the MediConnect platform prior to beginning Phase 8 Stage 3 Wave 0 (Foundation) and Wave 1 (Identity and Patient & Provider separation).

### 1.1 Preflight Environment Checks

```
========================================================================================
PREFLIGHT ENVIRONMENT AND SAFETY VERIFICATION
========================================================================================
[CHECK 1] Git Revision & Working Tree:
          Branch: feature/clinical-service
          HEAD Commit SHA: 655878e2b4c3e4d3e1847642b0a1293df474b127
          Staged Changes: 0 (Strict compliance)
          Working Tree: Modified files preserved, zero destructive resets.

[CHECK 2] Cafe POS Environment Protection:
          Container: cafe-cloud-postgres
          Port: 5432
          Status: Up 27 hours (healthy)
          Verdict: FULLY COMPLIANT (Zero interaction, completely isolated)

[CHECK 3] Host MySQL Port 3306 Protection:
          Host Port: 3306
          Verdict: FULLY COMPLIANT (Port 3306 never contacted; zero binds/queries)

[CHECK 4] MediConnect Test Container:
          Container: mediconnect-mysql84-test
          Host Port Binding: 127.0.0.1:3307 -> 3306/tcp
          Engine Version: MySQL 8.4.13 LTS Community Server - Innovation
          Status: Up 6 hours (healthy)
========================================================================================
```

---

## 2. Existing Database Inventory on Port 3307

Prior to any Stage 3 modifications, the isolated MySQL instance on port 3307 hosts the following databases:

| Database Name | Status | Table Count | Stage Origin | Protection Status |
| :--- | :--- | :---: | :--- | :--- |
| `information_schema` | System | N/A | MySQL Internal | Read-only |
| `mysql` | System | N/A | MySQL Internal | Read-only |
| `performance_schema` | System | N/A | MySQL Internal | Read-only |
| `sys` | System | N/A | MySQL Internal | Read-only |
| `mediconnect_integration_test` | Integration | 0 | Phase 8 Stage 1/2 | **PROTECTED — UNTOUCHED** |
| `mediconnect_appointment_test` | Integration | 13 | Phase 8 Stage 1 | **PROTECTED — UNTOUCHED** |
| `mediconnect_billing_test` | Integration | 9 | Phase 8 Stage 1 | **PROTECTED — UNTOUCHED** |

### 2.1 Preserved Stage 1 Schema Snapshots

1. **`mediconnect_appointment_test` (13 Tables):**  
   `appointments`, `clinical_audit_logs`, `consultations`, `departments`, `doctor_breaks`, `doctor_holidays`, `doctor_profiles`, `doctor_schedules`, `doctor_specialities`, `doctor_unavailable_periods`, `patient_profiles`, `specialities`, `users`.
2. **`mediconnect_billing_test` (9 Tables):**  
   `appointments`, `billing_webhook_events`, `invoice_items`, `invoices`, `outbox_events`, `payments`, `refunds`, `transactions`, `users`.
3. **`mediconnect_integration_test` (0 Tables):**  
   Clean integration scratch database utilized for rehearsal validation.

> [!IMPORTANT]
> The three Stage 1 databases above are strictly preserved and will NOT be overwritten, dropped, or modified during Stage 3 Wave 1. All Stage 3 Wave 1 activities are confined to newly created dedicated schemas.

---

## 3. Wave 1 Scope: Target Services & Schema Baseline

Wave 1 addresses the database separation of the two foundational upstream microservices:
1. **Identity Service (Port 8001)**
2. **Patient & Provider Service (Port 8002)**

### 3.1 Identity Service Schema Baseline

- **Owning Service:** Identity Service (`services/identity-service`)
- **Runtime Framework:** FastAPI + Standalone Django ORM Runtime (`src.db_settings`)
- **Target Schema Name:** `mediconnect_identity_test`
- **Target Database User:** `mediconnect_identity_user`

#### Table Definitions & Constraints

```
----------------------------------------------------------------------------------------
IDENTITY SERVICE: 3 OWNED TABLES
----------------------------------------------------------------------------------------
1. roles
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - role_name: VARCHAR(50) NOT NULL UNIQUE (Index: ix_roles_role_name)
   - description: TEXT NULL
   - Canonical Roles: PATIENT, DOCTOR, ADMIN, RECEPTIONIST

2. users
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - username: VARCHAR(150) NOT NULL UNIQUE (Index: ix_users_username)
   - email: VARCHAR(254) NOT NULL UNIQUE (Index: ix_users_email)
   - password_hash: VARCHAR(255) NOT NULL (PBKDF2 SHA256, 720k iterations)
   - phone: VARCHAR(20) NULL
   - is_active: BOOLEAN NOT NULL DEFAULT TRUE
   - is_verified: BOOLEAN NOT NULL DEFAULT FALSE
   - is_staff: BOOLEAN NOT NULL DEFAULT FALSE
   - is_superuser: BOOLEAN NOT NULL DEFAULT FALSE
   - last_login: DATETIME NULL
   - created_at: DATETIME(6) NOT NULL
   - updated_at: DATETIME(6) NOT NULL

3. user_roles
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - user_id: BIGINT NOT NULL (FK -> users.id ON DELETE CASCADE)
   - role_id: BIGINT NOT NULL (FK -> roles.id ON DELETE CASCADE)
   - assigned_by: BIGINT NULL (FK -> users.id ON DELETE SET NULL)
   - assigned_at: DATETIME(6) NOT NULL
   - Unique Constraint: UNIQUE KEY uniq_user_role (user_id, role_id)
----------------------------------------------------------------------------------------
```

### 3.2 Patient & Provider Service Schema Baseline

- **Owning Service:** Patient & Provider Service (`services/patient-provider-service`)
- **Runtime Framework:** FastAPI + SQLAlchemy 2.0 Declarative ORM
- **Target Schema Name:** `mediconnect_patient_provider_test`
- **Target Database User:** `mediconnect_provider_user`

#### Table Definitions & Constraints

```
----------------------------------------------------------------------------------------
PATIENT & PROVIDER SERVICE: 7 OWNED TABLES
----------------------------------------------------------------------------------------
1. departments
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - name: VARCHAR(100) NOT NULL UNIQUE (Index: ix_departments_name)
   - code: VARCHAR(20) NOT NULL UNIQUE (Index: ix_departments_code)
   - description: TEXT NOT NULL DEFAULT ''
   - head_of_department_id: BIGINT NULL (FK -> doctor_profiles.id ON DELETE SET NULL)
   - is_active: BOOLEAN NOT NULL DEFAULT TRUE (Index: ix_departments_is_active)
   - created_at: DATETIME NOT NULL
   - updated_at: DATETIME NOT NULL

2. specialities
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - name: VARCHAR(100) NOT NULL UNIQUE (Index: ix_specialities_name)
   - code: VARCHAR(30) NOT NULL UNIQUE (Index: ix_specialities_code)
   - department_id: BIGINT NOT NULL (FK -> departments.id ON DELETE CASCADE)
   - description: TEXT NOT NULL DEFAULT ''
   - is_active: BOOLEAN NOT NULL DEFAULT TRUE (Index: ix_specialities_is_active)
   - created_at: DATETIME NOT NULL
   - updated_at: DATETIME NOT NULL

3. doctor_specialities
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - doctor_id: BIGINT NOT NULL (FK -> doctor_profiles.id ON DELETE CASCADE)
   - speciality_id: BIGINT NOT NULL (FK -> specialities.id ON DELETE CASCADE)
   - is_primary: BOOLEAN NOT NULL DEFAULT FALSE
   - created_at: DATETIME NOT NULL
   - Unique Constraint: UNIQUE KEY uniq_doctor_speciality (doctor_id, speciality_id)

4. patient_profiles
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - user_id: BIGINT NOT NULL UNIQUE (Index: ix_patient_profiles_user_id) [LOGICAL FK]
   - date_of_birth: DATE NULL
   - gender: VARCHAR(10) NOT NULL DEFAULT ''
   - blood_group: VARCHAR(10) NOT NULL DEFAULT 'UNKNOWN'
   - emergency_contact_name: VARCHAR(100) NOT NULL DEFAULT ''
   - emergency_contact_phone: VARCHAR(20) NOT NULL DEFAULT ''
   - address: TEXT NOT NULL DEFAULT ''
   - medical_history_summary: TEXT NOT NULL DEFAULT ''
   - created_at: DATETIME NOT NULL
   - updated_at: DATETIME NOT NULL

5. doctor_profiles
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - user_id: BIGINT NOT NULL UNIQUE (Index: ix_doctor_profiles_user_id) [LOGICAL FK]
   - department_id: BIGINT NULL (FK -> departments.id ON DELETE SET NULL)
   - license_number: VARCHAR(100) NOT NULL UNIQUE (Index: ix_doctor_profiles_license_number)
   - consultation_fee: DECIMAL(10,2) NOT NULL DEFAULT 0.00
   - bio: TEXT NOT NULL DEFAULT ''
   - qualifications: VARCHAR(255) NOT NULL DEFAULT ''
   - years_of_experience: INT NOT NULL DEFAULT 0
   - is_available_for_telehealth: BOOLEAN NOT NULL DEFAULT TRUE
   - is_active: BOOLEAN NOT NULL DEFAULT TRUE
   - created_at: DATETIME NOT NULL
   - updated_at: DATETIME NOT NULL

6. receptionist_profiles
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - user_id: BIGINT NOT NULL UNIQUE (Index: ix_receptionist_profiles_user_id) [LOGICAL FK]
   - staff_id: VARCHAR(50) NOT NULL UNIQUE (Index: ix_receptionist_profiles_staff_id)
   - desk_location: VARCHAR(100) NOT NULL DEFAULT ''
   - shift_details: VARCHAR(100) NOT NULL DEFAULT ''
   - created_at: DATETIME NOT NULL
   - updated_at: DATETIME NOT NULL

7. admin_profiles
   - id: BIGINT AUTO_INCREMENT PRIMARY KEY
   - user_id: BIGINT NOT NULL UNIQUE (Index: ix_admin_profiles_user_id) [LOGICAL FK]
   - employee_id: VARCHAR(50) NOT NULL UNIQUE (Index: ix_admin_profiles_employee_id)
   - department_access: VARCHAR(100) NOT NULL DEFAULT 'GLOBAL'
   - office_location: VARCHAR(150) NOT NULL DEFAULT 'Executive Suite 100'
   - is_master_admin: BOOLEAN NOT NULL DEFAULT TRUE
   - created_at: DATETIME NOT NULL
   - updated_at: DATETIME NOT NULL
----------------------------------------------------------------------------------------
```

---

## 4. Cross-Service Reference Decoupling Analysis

In the original monolithic Django schema (`core/migrations/0001_initial.py`), `patient_profiles`, `doctor_profiles`, and `receptionist_profiles` held physical foreign keys:
```python
user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
```
This physical constraint bound the profiles schema to the `users` table in the shared database.

### 4.1 Independent Decoupling Verification
Inspection of `services/patient-provider-service/src/models.py` confirms that the standalone microservice implementation has **already eliminated physical foreign keys**:
- `user_id` is defined as a standalone indexed `BigInteger` column with a `unique=True` constraint.
- No physical `ForeignKey("users.id")` exists in the declarative model.
- Referential validation is handled via logical user validation through the Identity Service token/API interface.

---

## 5. Migration History & Source Dependencies

1. **Identity Service:**
   - Monolith Reference: `MediConnect-main/backend/django_app/apps/accounts/migrations/0001_initial.py`
   - Standalone Model: `services/identity-service/src/models.py`
   - Schema Engine: Django ORM syncdb/migrations with PyMySQL driver bridge.
2. **Patient & Provider Service:**
   - Monolith Reference: `MediConnect-main/backend/django_app/apps/core/migrations/` (0001, 0002, 0007)
   - Standalone Model: `services/patient-provider-service/src/models.py`
   - Schema Engine: SQLAlchemy 2.0 Declarative metadata.

---

## 6. Sanitized Service Connection Configurations

```
Identity Service (services/identity-service/src/config.py):
  DB_ENGINE: MySQL (PyMySQL)
  DB_HOST: 127.0.0.1
  DB_PORT: 3307
  DB_NAME: mediconnect_identity_test
  DB_USER: mediconnect_identity_user
  AUTH_METHOD: HMAC-SHA256 Bearer Token

Patient & Provider Service (services/patient-provider-service/src/config.py):
  DB_ENGINE: mysql+pymysql
  DB_HOST: 127.0.0.1
  DB_PORT: 3307
  DB_NAME: mediconnect_patient_provider_test
  DB_USER: mediconnect_provider_user
  CONNECTION_POOL: pool_pre_ping=True
```

---
*End of Baseline Discovery Report.*

