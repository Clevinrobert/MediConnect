# MediConnect — Appointment Service Database Schema & Ownership Mapping

**Document ID:** MEDICONNECT-ARCH-008  
**Revision:** 1.0 (Phase 5A Comprehensive Architecture Audit)  
**Phase:** Phase 5A — Database Ownership & Parity Mapping  
**Status:** Audit Complete / Awaiting User Approval for Phase 5B Extraction  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Database Ownership Principles & Scope

In accordance with the transitional shared-database architecture approved in `TARGET_ARCHITECTURE.md` and `DATABASE_OWNERSHIP.md`, **Appointment Service** holds exclusive logical write authority over five core hospital scheduling and booking tables in the MySQL 8.4 database (`mediconnect`).

### Strict Ownership Boundaries
1. **Exclusive Write Authority:** Only `appointment-service` is permitted to perform `INSERT`, `UPDATE`, or `DELETE` operations on its owned tables:
   - `doctor_schedules`
   - `doctor_breaks`
   - `doctor_holidays`
   - `doctor_unavailable_periods`
   - `appointments`
2. **Prohibited Operations:** `appointment-service` must **never** execute writes against tables owned by:
   - `identity-service` (`users`, `roles`, `user_roles`)
   - `patient-provider-service` (`departments`, `specialities`, `patient_profiles`, `doctor_profiles`, `doctor_specialities`, `receptionist_profiles`, `admin_profiles`)
   - `clinical-service` (`consultations`, `prescriptions`, `prescription_items`, `clinical_audit_logs`)
3. **No Destructive Migrations:** Existing MySQL table schemas, column types, lengths, primary keys, foreign keys, and indexes must be preserved with 100% byte-for-byte fidelity.

---

## 2. Authoritative Schema & Field-by-Field Parity

The table below maps the authoritative MySQL DDL (`mediconnect_schema.sql`), Django migrations (`0002_...`, `0003_...`), Django ORM models (`apps/core/models.py`), and the target SQLAlchemy 2.0 models for `appointment-service`.

```mermaid
erDiagram
    doctor_profiles ||--o{ doctor_schedules : "has shifts"
    doctor_profiles ||--o{ doctor_breaks : "has breaks"
    doctor_profiles ||--o{ doctor_holidays : "has holidays"
    doctor_profiles ||--o{ doctor_unavailable_periods : "has unavailable blocks"
    doctor_profiles ||--o{ appointments : "attends"
    patient_profiles ||--o{ appointments : "books"
    users ||--o{ appointments : "creates / cancels"
    users ||--o{ doctor_unavailable_periods : "creates"
    appointments ||--o| consultations : "linked (Clinical Service)"

    doctor_schedules {
        BIGINT id PK
        BIGINT doctor_id FK
        SMALLINT weekday
        TIME start_time
        TIME end_time
        INT slot_duration_minutes
        DATE effective_from
        DATE effective_until
        TINYINT is_active
        DATETIME created_at
        DATETIME updated_at
    }

    doctor_breaks {
        BIGINT id PK
        BIGINT doctor_id FK
        SMALLINT weekday
        TIME start_time
        TIME end_time
        VARCHAR description
        DATE effective_from
        DATE effective_until
        TINYINT is_active
        DATETIME created_at
        DATETIME updated_at
    }

    doctor_holidays {
        BIGINT id PK
        BIGINT doctor_id FK
        DATE holiday_date
        VARCHAR description
        DATETIME created_at
    }

    doctor_unavailable_periods {
        BIGINT id PK
        BIGINT doctor_id FK
        DATETIME start_datetime
        DATETIME end_datetime
        VARCHAR reason
        BIGINT created_by_id FK
        DATETIME created_at
    }

    appointments {
        BIGINT id PK
        BIGINT patient_id FK
        BIGINT doctor_id FK
        DATE appointment_date
        TIME start_time
        TIME end_time
        VARCHAR appointment_type
        VARCHAR status
        TEXT reason_for_visit
        TEXT cancellation_reason
        BIGINT cancelled_by_id FK
        DATETIME cancelled_at
        BIGINT created_by_id FK
        DATETIME created_at
        DATETIME updated_at
    }
```

---

### Table 1: `doctor_schedules`

Weekly recurring working shifts and slot duration definitions for doctors.

| Column Name | MySQL DDL Type | Django Migration Type | Django ORM Field | Target SQLAlchemy 2.0 Model | Nullable | Default | Constraints & Indexes |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `id` | `BIGINT` | `BigAutoField` | `BigAutoField(primary_key=True)` | `Integer/BigInteger, primary_key=True, autoincrement=True` | No | Auto | Primary Key |
| `doctor_id` | `BIGINT` | `ForeignKey(DoctorProfile)` | `ForeignKey(DoctorProfile, on_delete=CASCADE)` | `BigInteger, ForeignKey("doctor_profiles.id", on_delete="CASCADE")` | No | — | Foreign Key, Indexed |
| `weekday` | `SMALLINT UNSIGNED` | `PositiveSmallIntegerField` | `PositiveSmallIntegerField(choices=WEEKDAY_CHOICES)` | `SmallInteger, nullable=False` | No | — | Index: `idx_doc_sched_weekday` (0=Mon, 6=Sun) |
| `start_time` | `TIME` | `TimeField` | `TimeField(db_index=True)` | `Time, nullable=False` | No | — | Composite Index: `idx_doc_sched_times` |
| `end_time` | `TIME` | `TimeField` | `TimeField(db_index=True)` | `Time, nullable=False` | No | — | Composite Index: `idx_doc_sched_times` |
| `slot_duration_minutes` | `INT UNSIGNED` | `PositiveIntegerField` | `PositiveIntegerField(default=30)` | `Integer, nullable=False, default=30` | No | `30` | Duration in minutes (5–240) |
| `effective_from` | `DATE` | `DateField` | `DateField(null=True, blank=True)` | `Date, nullable=True` | Yes | `NULL` | Activation date boundary |
| `effective_until` | `DATE` | `DateField` | `DateField(null=True, blank=True)` | `Date, nullable=True` | Yes | `NULL` | Expiration date boundary |
| `is_active` | `TINYINT(1)` | `BooleanField` | `BooleanField(default=True, db_index=True)` | `Boolean, nullable=False, default=True` | No | `1` | Shift active flag |
| `created_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now_add=True)` | `DateTime(timezone=True), default=func.now()` | No | `now()` | Audit timestamp |
| `updated_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now=True)` | `DateTime(timezone=True), default=func.now(), onupdate=func.now()` | No | `now()` | Audit timestamp |

**Indexes & Constraints on `doctor_schedules`:**
- `PRIMARY KEY (id)`
- `CONSTRAINT fk_doc_sched_doctor FOREIGN KEY (doctor_id) REFERENCES doctor_profiles(id) ON DELETE CASCADE`
- `INDEX idx_doc_sched_lookup (doctor_id, weekday, is_active)`
- `INDEX idx_doc_sched_weekday (weekday)`
- `INDEX idx_doc_sched_times (start_time, end_time)`

---

### Table 2: `doctor_breaks`

Recurring or specific breaks within working shifts (e.g., daily lunch 12:30–13:30).

| Column Name | MySQL DDL Type | Django Migration Type | Django ORM Field | Target SQLAlchemy 2.0 Model | Nullable | Default | Constraints & Indexes |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `id` | `BIGINT` | `BigAutoField` | `BigAutoField(primary_key=True)` | `Integer/BigInteger, primary_key=True, autoincrement=True` | No | Auto | Primary Key |
| `doctor_id` | `BIGINT` | `ForeignKey(DoctorProfile)` | `ForeignKey(DoctorProfile, on_delete=CASCADE)` | `BigInteger, ForeignKey("doctor_profiles.id", on_delete="CASCADE")` | No | — | Foreign Key, Indexed |
| `weekday` | `SMALLINT UNSIGNED` | `PositiveSmallIntegerField` | `PositiveSmallIntegerField(null=True, blank=True)` | `SmallInteger, nullable=True` | Yes | `NULL` | `NULL` = Daily break, 0–6 = Weekday |
| `start_time` | `TIME` | `TimeField` | `TimeField()` | `Time, nullable=False` | No | — | Break start boundary |
| `end_time` | `TIME` | `TimeField` | `TimeField()` | `Time, nullable=False` | No | — | Break end boundary |
| `description` | `VARCHAR(100)` | `CharField(max_length=100)`| `CharField(max_length=100, default='Lunch Break')` | `String(100), nullable=False, default='Lunch Break'` | No | `'Lunch Break'` | Break description label |
| `effective_from` | `DATE` | `DateField` | `DateField(null=True, blank=True)` | `Date, nullable=True` | Yes | `NULL` | Activation date boundary |
| `effective_until` | `DATE` | `DateField` | `DateField(null=True, blank=True)` | `Date, nullable=True` | Yes | `NULL` | Expiration date boundary |
| `is_active` | `TINYINT(1)` | `BooleanField` | `BooleanField(default=True, db_index=True)` | `Boolean, nullable=False, default=True` | No | `1` | Break active flag |
| `created_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now_add=True)` | `DateTime(timezone=True), default=func.now()` | No | `now()` | Audit timestamp |
| `updated_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now=True)` | `DateTime(timezone=True), default=func.now(), onupdate=func.now()` | No | `now()` | Audit timestamp |

**Indexes & Constraints on `doctor_breaks`:**
- `PRIMARY KEY (id)`
- `CONSTRAINT fk_doc_breaks_doctor FOREIGN KEY (doctor_id) REFERENCES doctor_profiles(id) ON DELETE CASCADE`
- `INDEX idx_doc_breaks_lookup (doctor_id, is_active)`
- `INDEX idx_doc_breaks_weekday (weekday)`

---

### Table 3: `doctor_holidays`

Full calendar day closures or leaves for doctors or hospital-wide facilities.

| Column Name | MySQL DDL Type | Django Migration Type | Django ORM Field | Target SQLAlchemy 2.0 Model | Nullable | Default | Constraints & Indexes |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `id` | `BIGINT` | `BigAutoField` | `BigAutoField(primary_key=True)` | `Integer/BigInteger, primary_key=True, autoincrement=True` | No | Auto | Primary Key |
| `doctor_id` | `BIGINT` | `ForeignKey(DoctorProfile)` | `ForeignKey(DoctorProfile, on_delete=CASCADE)` | `BigInteger, ForeignKey("doctor_profiles.id", on_delete="CASCADE")` | No | — | Foreign Key, Composite Unique |
| `holiday_date` | `DATE` | `DateField` | `DateField(db_index=True)` | `Date, nullable=False` | No | — | Calendar holiday date, Indexed |
| `description` | `VARCHAR(255)` | `CharField(max_length=255)`| `CharField(max_length=255, default='Annual Leave / Public Holiday')` | `String(255), nullable=False, default='Annual Leave / Public Holiday'` | No | `'Annual Leave...'` | Holiday description |
| `created_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now_add=True)` | `DateTime(timezone=True), default=func.now()` | No | `now()` | Audit timestamp |

**Indexes & Constraints on `doctor_holidays`:**
- `PRIMARY KEY (id)`
- `CONSTRAINT fk_doc_holidays_doctor FOREIGN KEY (doctor_id) REFERENCES doctor_profiles(id) ON DELETE CASCADE`
- `UNIQUE KEY uniq_doctor_holiday (doctor_id, holiday_date)`
- `INDEX idx_doc_holidays_date (holiday_date)`

---

### Table 4: `doctor_unavailable_periods`

Arbitrary datetime intervals where doctor is blocked (e.g., surgeries, conferences).

| Column Name | MySQL DDL Type | Django Migration Type | Django ORM Field | Target SQLAlchemy 2.0 Model | Nullable | Default | Constraints & Indexes |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `id` | `BIGINT` | `BigAutoField` | `BigAutoField(primary_key=True)` | `Integer/BigInteger, primary_key=True, autoincrement=True` | No | Auto | Primary Key |
| `doctor_id` | `BIGINT` | `ForeignKey(DoctorProfile)` | `ForeignKey(DoctorProfile, on_delete=CASCADE)` | `BigInteger, ForeignKey("doctor_profiles.id", on_delete="CASCADE")` | No | — | Foreign Key, Indexed |
| `start_datetime` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(db_index=True)` | `DateTime(timezone=True), nullable=False` | No | — | Interval start boundary, Indexed |
| `end_datetime` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(db_index=True)` | `DateTime(timezone=True), nullable=False` | No | — | Interval end boundary, Indexed |
| `reason` | `VARCHAR(255)` | `CharField(max_length=255)`| `CharField(max_length=255, default='', blank=True)` | `String(255), nullable=False, default=''` | No | `''` | Reason for unavailability |
| `created_by_id` | `BIGINT` | `ForeignKey(settings.AUTH_USER_MODEL)` | `ForeignKey(User, on_delete=SET_NULL, null=True)` | `BigInteger, ForeignKey("users.id", on_delete="SET NULL"), nullable=True` | Yes | `NULL` | User creating the block |
| `created_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now_add=True)` | `DateTime(timezone=True), default=func.now()` | No | `now()` | Audit timestamp |

**Indexes & Constraints on `doctor_unavailable_periods`:**
- `PRIMARY KEY (id)`
- `CONSTRAINT fk_doc_unavail_doctor FOREIGN KEY (doctor_id) REFERENCES doctor_profiles(id) ON DELETE CASCADE`
- `CONSTRAINT fk_doc_unavail_user FOREIGN KEY (created_by_id) REFERENCES users(id) ON DELETE SET NULL`
- `INDEX idx_doc_unavail_range (doctor_id, start_datetime, end_datetime)`

---

### Table 5: `appointments`

Central clinical appointment booking and lifecycle entity.

| Column Name | MySQL DDL Type | Django Migration Type | Django ORM Field | Target SQLAlchemy 2.0 Model | Nullable | Default | Constraints & Indexes |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `id` | `BIGINT` | `BigAutoField` | `BigAutoField(primary_key=True)` | `Integer/BigInteger, primary_key=True, autoincrement=True` | No | Auto | Primary Key |
| `patient_id` | `BIGINT` | `ForeignKey(PatientProfile)` | `ForeignKey(PatientProfile, on_delete=PROTECT)` | `BigInteger, ForeignKey("patient_profiles.id", on_delete="RESTRICT")` | No | — | Foreign Key, Indexed |
| `doctor_id` | `BIGINT` | `ForeignKey(DoctorProfile)` | `ForeignKey(DoctorProfile, on_delete=PROTECT)` | `BigInteger, ForeignKey("doctor_profiles.id", on_delete="RESTRICT")` | No | — | Foreign Key, Indexed |
| `appointment_date` | `DATE` | `DateField` | `DateField(db_index=True)` | `Date, nullable=False` | No | — | Appointment date, Indexed |
| `start_time` | `TIME` | `TimeField` | `TimeField(db_index=True)` | `Time, nullable=False` | No | — | Slot start time, Indexed |
| `end_time` | `TIME` | `TimeField` | `TimeField(db_index=True)` | `Time, nullable=False` | No | — | Slot end time, Indexed |
| `appointment_type` | `VARCHAR(20)` | `CharField(max_length=20)`| `CharField(max_length=20, default='IN_PERSON')` | `String(20), nullable=False, default='IN_PERSON'` | No | `'IN_PERSON'` | `'IN_PERSON'` or `'TELEHEALTH'` |
| `status` | `VARCHAR(20)` | `CharField(max_length=20)`| `CharField(max_length=20, default='CONFIRMED')` | `String(20), nullable=False, default='CONFIRMED'` | No | `'CONFIRMED'` | State machine status, Indexed |
| `reason_for_visit` | `TEXT` | `TextField` | `TextField(blank=True, default='')` | `Text, nullable=False, default=''` | No | `''` | Clinical complaint (Confidential) |
| `cancellation_reason` | `TEXT` | `TextField` | `TextField(blank=True, default='')` | `Text, nullable=False, default=''` | No | `''` | Cancellation justification |
| `cancelled_by_id` | `BIGINT` | `ForeignKey(User)` | `ForeignKey(User, on_delete=SET_NULL, null=True)` | `BigInteger, ForeignKey("users.id", on_delete="SET NULL"), nullable=True` | Yes | `NULL` | User who cancelled |
| `cancelled_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(null=True, blank=True)` | `DateTime(timezone=True), nullable=True` | Yes | `NULL` | Cancellation timestamp |
| `created_by_id` | `BIGINT` | `ForeignKey(User)` | `ForeignKey(User, on_delete=SET_NULL, null=True)` | `BigInteger, ForeignKey("users.id", on_delete="SET NULL"), nullable=True` | Yes | `NULL` | Booking user / creator |
| `created_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now_add=True)` | `DateTime(timezone=True), default=func.now()` | No | `now()` | Audit timestamp |
| `updated_at` | `DATETIME(6)` | `DateTimeField` | `DateTimeField(auto_now=True)` | `DateTime(timezone=True), default=func.now(), onupdate=func.now()` | No | `now()` | Audit timestamp |

**Indexes & Constraints on `appointments`:**
- `PRIMARY KEY (id)`
- `CONSTRAINT fk_appointments_patient FOREIGN KEY (patient_id) REFERENCES patient_profiles(id) ON DELETE RESTRICT`
- `CONSTRAINT fk_appointments_doctor FOREIGN KEY (doctor_id) REFERENCES doctor_profiles(id) ON DELETE RESTRICT`
- `CONSTRAINT fk_appointments_cancelled_by FOREIGN KEY (cancelled_by_id) REFERENCES users(id) ON DELETE SET NULL`
- `CONSTRAINT fk_appointments_created_by FOREIGN KEY (created_by_id) REFERENCES users(id) ON DELETE SET NULL`
- `INDEX idx_appointments_doc_date_stat (doctor_id, appointment_date, status)`
- `INDEX idx_appointments_patient_stat (patient_id, status)`
- `INDEX idx_appointments_date_stat (appointment_date, status)`
- `INDEX idx_appointments_times (start_time, end_time)`

---

## 3. Foreign Key Relationships & Transitional Constraints

### 1. Outbound Foreign Key Relationships
The Appointment Service owns foreign keys targeting tables outside its domain:
- `doctor_schedules.doctor_id -> doctor_profiles.id` (`ON DELETE CASCADE`)
- `doctor_breaks.doctor_id -> doctor_profiles.id` (`ON DELETE CASCADE`)
- `doctor_holidays.doctor_id -> doctor_profiles.id` (`ON DELETE CASCADE`)
- `doctor_unavailable_periods.doctor_id -> doctor_profiles.id` (`ON DELETE CASCADE`)
- `doctor_unavailable_periods.created_by_id -> users.id` (`ON DELETE SET NULL`)
- `appointments.doctor_id -> doctor_profiles.id` (`ON DELETE RESTRICT`)
- `appointments.patient_id -> patient_profiles.id` (`ON DELETE RESTRICT`)
- `appointments.created_by_id -> users.id` (`ON DELETE SET NULL`)
- `appointments.cancelled_by_id -> users.id` (`ON DELETE SET NULL`)

**Transitional Shared-Database Handling (Phase 5):**
- MySQL 8.4 InnoDB enforces these physical constraints.
- In SQLAlchemy 2.0 models, foreign keys are declared as `ForeignKey("doctor_profiles.id")`, `ForeignKey("patient_profiles.id")`, and `ForeignKey("users.id")`.
- When testing in an isolated SQLite environment, `sqlite_foreign_keys = ON` is configured, with `BigInteger().with_variant(Integer, "sqlite")` ensuring proper primary key autoincrement compatibility.

**Decoupled Database Handling (Future Phase 8):**
- Physical MySQL foreign keys will be replaced with **logical keys** (`doctor_id: int`, `patient_id: int`, `created_by_id: int`).
- Entity existence and status will be validated via internal gRPC / REST API calls to `patient-provider-service` and `identity-service`.

### 2. Inbound Foreign Key Relationships
External services maintain foreign keys pointing into `appointments`:
- **Clinical Service:** `consultations.appointment_id -> appointments.id` (`UNIQUE, ON DELETE RESTRICT`)
- **Impact on Appointment Service:** An appointment cannot be deleted physically from the database once a consultation record exists. This reinforces the business rule: **Appointments are never physically deleted; they are cancelled via soft state (`status='CANCELLED'`).**

---

## 4. Indexing Strategy & Query Optimization

The Appointment Service query access patterns require tight, low-latency execution:

1. **Available Slot Generation:**
   - Evaluates active shifts: `WHERE doctor_id = ? AND weekday = ? AND is_active = 1` -> Covered by `idx_doc_sched_lookup`.
   - Evaluates active breaks: `WHERE doctor_id = ? AND is_active = 1` -> Covered by `idx_doc_breaks_lookup`.
   - Evaluates active bookings: `WHERE doctor_id = ? AND appointment_date = ? AND status IN ('CONFIRMED', 'PENDING')` -> Covered by `idx_appointments_doc_date_stat`.
2. **Double-Booking Overlap Check:**
   - Evaluates `doctor_id = ? AND appointment_date = ? AND status IN (...) AND start_time < ? AND end_time > ?`.
   - Filtered by `idx_appointments_doc_date_stat` down to the exact doctor, date, and status subset; InnoDB then scans only the few appointments for that day against `start_time` and `end_time`.
3. **Patient Conflict Check:**
   - Evaluates `patient_id = ? AND appointment_date = ? AND status IN ('CONFIRMED', 'PENDING')`.
   - Covered by `idx_appointments_patient_stat`.
4. **Administrative Listing & KPI Aggregation:**
   - Filtered by `appointment_date = ? AND status = ?` -> Covered by `idx_appointments_date_stat`.

---

## 5. Least-Privilege MySQL User Grants

To enforce microservice boundary isolation at the database layer, `appointment-service` operates under a dedicated database user `mediconnect_appointment_user`.

```sql
-- Create dedicated database user
CREATE USER IF NOT EXISTS 'mediconnect_appointment_user'@'%' 
IDENTIFIED BY 'SecureAppointmentMicroservicePassword2026!';

-- 1. Full CRUD permissions on the 5 exclusively owned tables
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect`.`doctor_schedules` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect`.`doctor_breaks` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect`.`doctor_holidays` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect`.`doctor_unavailable_periods` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect`.`appointments` TO 'mediconnect_appointment_user'@'%';

-- 2. Read-Only permissions on referenced foreign tables (Patient & Provider Service, Identity Service)
GRANT SELECT ON `mediconnect`.`doctor_profiles` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON `mediconnect`.`patient_profiles` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON `mediconnect`.`departments` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON `mediconnect`.`specialities` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON `mediconnect`.`doctor_specialities` TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON `mediconnect`.`users` TO 'mediconnect_appointment_user'@'%';

-- 3. Read-Only permission on consultations (to display consultation status in appointment details)
GRANT SELECT ON `mediconnect`.`consultations` TO 'mediconnect_appointment_user'@'%';

-- 4. Explicitly DENY write operations on non-owned tables
REVOKE INSERT, UPDATE, DELETE ON `mediconnect`.`doctor_profiles` FROM 'mediconnect_appointment_user'@'%';
REVOKE INSERT, UPDATE, DELETE ON `mediconnect`.`patient_profiles` FROM 'mediconnect_appointment_user'@'%';
REVOKE INSERT, UPDATE, DELETE ON `mediconnect`.`departments` FROM 'mediconnect_appointment_user'@'%';
REVOKE INSERT, UPDATE, DELETE ON `mediconnect`.`users` FROM 'mediconnect_appointment_user'@'%';
REVOKE INSERT, UPDATE, DELETE ON `mediconnect`.`consultations` FROM 'mediconnect_appointment_user'@'%';

FLUSH PRIVILEGES;
```

