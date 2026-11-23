# Appointment Service — Database Ownership & Data Architecture

## 1. Domain Ownership Overview

The **Appointment Service** (Port 8003) is the authoritative, single system of record for all doctor scheduling, provider availability, break definitions, holiday calendars, unavailability periods, and appointment booking lifecycles within the MediConnect platform.

### Authoritative Owned Tables (5 Tables)

| Table Name | Primary Responsibility | Data Classification |
|---|---|---|
| `doctor_schedules` | Doctor weekly shift schedules per day of week (0=Mon .. 6=Sun) with start/end times and slot durations | Internal / Operational |
| `doctor_breaks` | Intraday intermission/break intervals tied to specific doctor shift schedules | Internal / Operational |
| `doctor_holidays` | Full-day leaves and closures (doctor-specific or fanned out across active doctors for hospital-wide closures) | Internal / Operational |
| `doctor_unavailable_periods` | Partial-day temporary unavailability intervals with reason categories | Internal / Operational |
| `appointments` | Booked, rescheduled, cancelled, confirmed, or completed patient-doctor consultations | Sensitive / Clinical-Admin |

---

## 2. Relational Schema & MySQL Parity

All 5 owned tables match the authoritative MySQL schema definitions in MediConnect. Primary key auto-increment behaviors, column data types, foreign key cascades, and unique constraints are 100% preserved.

```mermaid
erDiagram
    doctor_schedules ||--o{ doctor_breaks : "has intraday"
    doctor_profiles ||--o{ doctor_schedules : "assigned to"
    doctor_profiles ||--o{ doctor_holidays : "requests"
    doctor_profiles ||--o{ doctor_unavailable_periods : "declares"
    doctor_profiles ||--o{ appointments : "conducts"
    patient_profiles ||--o{ appointments : "attends"
    users ||--o{ appointments : "creates / cancels"

    doctor_schedules {
        BIGINT id PK
        BIGINT doctor_id FK
        INT day_of_week
        TIME start_time
        TIME end_time
        INT slot_duration
        BOOLEAN is_active
        DATETIME created_at
        DATETIME updated_at
    }

    doctor_breaks {
        BIGINT id PK
        BIGINT schedule_id FK
        TIME start_time
        TIME end_time
        VARCHAR_100 description
        DATETIME created_at
    }

    doctor_holidays {
        BIGINT id PK
        BIGINT doctor_id FK "NOT NULL - fanned out to each active doctor"
        DATE holiday_date
        VARCHAR_255 description
        DATETIME created_at
    }

    doctor_unavailable_periods {
        BIGINT id PK
        BIGINT doctor_id FK
        DATE start_date
        DATE end_date
        TIME start_time
        TIME end_time
        VARCHAR_255 reason
        DATETIME created_at
    }

    appointments {
        BIGINT id PK
        BIGINT patient_id FK
        BIGINT doctor_id FK
        DATE appointment_date
        TIME start_time
        TIME end_time
        VARCHAR_20 status
        VARCHAR_20 appointment_type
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

## 3. Hospital-Wide Holiday Semantics & Known Limitation

### Schema Reality
In the authoritative database schema, `doctor_holidays.doctor_id` is defined as `NOT NULL` with a composite unique constraint `UNIQUE KEY uniq_doctor_holiday (doctor_id, holiday_date)`. A `NULL` doctor ID cannot be stored.

### Implementation Behavior
When an administrator declares a hospital-wide holiday (`doctor_id=None`):
1. `ScheduleService.create_hospital_holiday` queries all currently active doctors (`DoctorProfile.is_active == True`).
2. It creates an individual `DoctorHoliday` record for each active doctor for that date, ensuring the `NOT NULL` constraint is satisfied.
3. Bookable slot generation on that date evaluates `DoctorHoliday.doctor_id == doctor_id`, which suppresses all slots for those doctors.

### Known Limitation (FINDING-L1)
Doctors created or activated *after* a hospital-wide holiday has been declared do not retroactively inherit the holiday record. In Phase 7 (final microservice decoupling), a dedicated `hospital_closures` table or nullable `doctor_id` column will be introduced.

---

## 4. Boundary Crossings & Read-Only External Tables

The Appointment Service interacts with external microservice domains strictly in read-only mode:

1. **Patient & Provider Service Boundaries:**
   - `doctor_profiles`: Read-only. Used to verify doctor existence, active status, consultation fees, and associated department. Row locks are acquired on this entity for mutual exclusion during booking.
   - `patient_profiles`: Read-only. Used to verify patient identity and link appointments.
   - `departments`: Read-only. Used during slot generation and booking to verify `department.is_active == True`. If the department is inactive, doctor slot availability is completely suppressed.
   - `specialities` & `doctor_specialities`: Read-only. Referenced during provider lookup.

2. **Identity Service Boundaries:**
   - `users`: Read-only. Referenced by `created_by_id` and `cancelled_by_id` on appointments. User authentication and JWT tokens are verified cryptographically via shared HMAC secret keys without direct database queries on every HTTP request.

3. **Clinical Service Boundaries (Upcoming Phase 6):**
   - `consultations` and `clinical_audit_logs`: The Appointment Service does not write clinical notes, prescriptions, diagnoses, or consultation encounter records.
   - Appointment status updates to `IN_PROGRESS` or `COMPLETED` are restricted from receptionists and admins, and are triggered by clinical encounter workflows.

---

## 5. Database User & Principle of Least Privilege

In production deployments, the Appointment Service connects to MySQL using a dedicated service user account `mediconnect_appointment_user`.

### Least-Privilege Grants

```sql
-- Create dedicated service user
CREATE USER 'mediconnect_appointment_user'@'%' IDENTIFIED BY 'StrongAppointmentPassword2026!';

-- Read-Write grants ONLY on authoritative owned tables
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.doctor_schedules TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.doctor_breaks TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.doctor_holidays TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.doctor_unavailable_periods TO 'mediconnect_appointment_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.appointments TO 'mediconnect_appointment_user'@'%';

-- Read-ONLY grants on external entity tables
GRANT SELECT ON mediconnect.doctor_profiles TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON mediconnect.patient_profiles TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON mediconnect.departments TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON mediconnect.specialities TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON mediconnect.doctor_specialities TO 'mediconnect_appointment_user'@'%';
GRANT SELECT ON mediconnect.users TO 'mediconnect_appointment_user'@'%';

-- Explicitly NO permissions on authentication or clinical record tables
REVOKE ALL PRIVILEGES ON mediconnect.roles FROM 'mediconnect_appointment_user'@'%';
REVOKE ALL PRIVILEGES ON mediconnect.user_roles FROM 'mediconnect_appointment_user'@'%';
REVOKE ALL PRIVILEGES ON mediconnect.consultations FROM 'mediconnect_appointment_user'@'%';
REVOKE ALL PRIVILEGES ON mediconnect.prescriptions FROM 'mediconnect_appointment_user'@'%';
REVOKE ALL PRIVILEGES ON mediconnect.clinical_notes FROM 'mediconnect_appointment_user'@'%';

FLUSH PRIVILEGES;
```

---

## 6. Zero Migration & Schema Preservation Policy

- **No Schema Changes:** The service operates directly on the existing MySQL schema.
- **No Migration Execution:** Liquibase, Alembic, or Django migrations must never be executed against the live database from this microservice.
- **ORM Compatibility:** SQLAlchemy 2.0 declarative models map directly to existing table and column names (`__tablename__`, exact column types, BigInteger primary keys).
