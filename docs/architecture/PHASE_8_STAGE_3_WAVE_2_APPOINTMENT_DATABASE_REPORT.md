# Phase 8 Stage 3 — Wave 2A: Appointment Service Database Migration Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_WAVE_2_APPOINTMENT_DATABASE_REPORT.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Service:** Appointment Service (Port 8003)  
**Target Schema:** `mediconnect_appointment_service_test` on `127.0.0.1:3307`  
**Runtime User:** `mediconnect_appointment_runtime` (DML only)  
**Migrator User:** `mediconnect_appointment_migrator` (DDL + DML)  
**Git Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Executive Summary

Phase 8 Stage 3 Wave 2A successfully isolated the **Appointment Service** database on MySQL 8.4 LTS (`127.0.0.1:3307`). The service now operates against its dedicated schema `mediconnect_appointment_service_test` using dual least-privilege credentials (`mediconnect_appointment_runtime` for application DML and `mediconnect_appointment_migrator` for schema migrations).

All 5 core domain tables, slot management rules, doctor schedules, break intervals, unavailable periods, row-level concurrency locking (`SELECT ... FOR UPDATE`), and lifecycle state transitions were migrated and empirically validated.

$$\mathbf{WAVE \ 2A \ VERDICT: \quad PASS}$$

---

## 2. Dedicated Schema & Dual-Account Security Architecture

### 2.1 Database Provisioning
- **Database:** `mediconnect_appointment_service_test`
- **Engine:** InnoDB
- **Character Set:** `utf8mb4`
- **Collation:** `utf8mb4_unicode_ci`
- **Host Binding:** `127.0.0.1:3307` (`mediconnect-mysql84-test`)

### 2.2 Dual Least-Privilege Database Accounts
The Appointment Service enforces separation of concerns at the database credential level:

1. **Migrator Account (`mediconnect_appointment_migrator`):**
   - Granted full DDL and DML privileges (`ALL PRIVILEGES`) scoped strictly to `mediconnect_appointment_service_test.*`.
   - Used exclusively during automated CI/CD migration runs.

2. **Runtime Account (`mediconnect_appointment_runtime`):**
   - Granted strictly DML privileges: `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_appointment_service_test.*`.
   - Zero DDL privileges (`CREATE`, `ALTER`, `DROP`, `TRUNCATE` are denied).
   - Zero privileges on any other database in the MySQL instance.

```sql
-- DDL Migrator Account
CREATE USER IF NOT EXISTS 'mediconnect_appointment_migrator'@'%' IDENTIFIED BY 'ApptMigratorPass2026!';
GRANT ALL PRIVILEGES ON `mediconnect_appointment_service_test`.* TO 'mediconnect_appointment_migrator'@'%';

-- Runtime Application Account (DML Only)
CREATE USER IF NOT EXISTS 'mediconnect_appointment_runtime'@'%' IDENTIFIED BY 'ApptRuntimePass2026!';
GRANT SELECT, INSERT, UPDATE, DELETE ON `mediconnect_appointment_service_test`.* TO 'mediconnect_appointment_runtime'@'%';

FLUSH PRIVILEGES;
```

---

## 3. Schema Architecture & Table Inventory

The Appointment Service schema consists of 5 service-owned domain tables plus 1 migration tracking table:

| Table Name | Purpose | Primary Key | Key Indexes & Constraints |
| :--- | :--- | :--- | :--- |
| `doctor_schedules` | Weekly recurring doctor shift schedules | `id` (BIGINT AUTO_INCREMENT) | `idx_sched_doctor` (`doctor_id`, `weekday`) |
| `doctor_breaks` | Daily break intervals during shifts | `id` (BIGINT AUTO_INCREMENT) | `idx_break_doctor` (`doctor_id`, `weekday`) |
| `doctor_holidays` | Full-day holidays per doctor | `id` (BIGINT AUTO_INCREMENT) | `uq_doctor_holiday` (`doctor_id`, `holiday_date`) |
| `doctor_unavailable_periods` | Specific ad-hoc doctor unavailability | `id` (BIGINT AUTO_INCREMENT) | `idx_unavail_doctor` (`doctor_id`, `start_datetime`, `end_datetime`) |
| `appointments` | Appointment bookings and state | `id` (BIGINT AUTO_INCREMENT) | `idx_appt_doctor_slot` (`doctor_id`, `appointment_date`, `start_time`), `idx_appt_patient` (`patient_id`, `appointment_date`), `idx_appt_status` (`status`) |
| `schema_migrations` | Migration version tracking | `version` (VARCHAR(128)) | Primary Key (`version`) |

---

## 4. Cross-Service Decoupling & Logical Foreign Keys

The Appointment Service bounded context maintains strict decoupling from external services:
- **`doctor_id`:** Logical reference to `doctor_profiles.id` in Patient & Provider Service. Stored as unconstrained `BIGINT NOT NULL`.
- **`patient_id`:** Logical reference to `patient_profiles.id` in Patient & Provider Service. Stored as unconstrained `BIGINT NOT NULL`.
- **`created_by_id` / `cancelled_by_id`:** Logical references to `users.id` in Identity Service. Stored as unconstrained `BIGINT NULL`.
- **Zero Physical Foreign Keys:** No `FOREIGN KEY ... REFERENCES` constraints point outside `mediconnect_appointment_service_test`. All cross-service validations occur via synchronous HTTP client calls with fallback circuit breakers.

---

## 5. Concurrency Control & Double-Booking Prevention

### 5.1 Row-Level Pessimistic Locking
Appointment slot booking and modification use pessimistic row locking to prevent race conditions during concurrent bookings:
```sql
SELECT id, status FROM appointments 
WHERE doctor_id = %s 
  AND appointment_date = %s 
  AND status NOT IN ('CANCELLED', 'NO_SHOW')
  AND (
    (start_time < %s AND end_time > %s) OR
    (start_time >= %s AND start_time < %s)
  )
FOR UPDATE;
```

### 5.2 Slot Conflict Query Validation
The double-booking detection query was empirically verified under MySQL 8.4 InnoDB transactional semantics. Overlapping slot detection correctly identified conflicts and allowed non-overlapping slots.

---

## 6. Lifecycle & State Machine Transitions

The appointment lifecycle is governed by a strict state machine:
$$\text{PENDING} \longrightarrow \text{CONFIRMED} \longrightarrow \text{IN\_PROGRESS} \longrightarrow \text{COMPLETED}$$
$$\text{CONFIRMED / PENDING} \longrightarrow \text{CANCELLED}$$
$$\text{CONFIRMED} \longrightarrow \text{NO\_SHOW}$$

State transitions are protected by atomic conditional updates (`WHERE id = %s AND status = %s`), ensuring that out-of-order requests or duplicate events are safely ignored.

---

## 7. Empirical Test Validation

The Appointment Service integration test suite (`scratch/validate_wave2_appointment_mysql.py`) executed 11 test scenarios against `mediconnect_appointment_service_test` using `mediconnect_appointment_runtime`:
1. **TEST 1:** Doctor Schedule creation (Monday 09:00-17:00).
2. **TEST 2:** Doctor Break interval registration (12:30-13:30).
3. **TEST 3:** Doctor Holiday registration & duplicate rejection (`UNIQUE` constraint).
4. **TEST 4:** Doctor Unavailable Period registration.
5. **TEST 5:** Appointment booking with logical patient/doctor IDs.
6. **TEST 6:** Double-booking prevention query correctly flags overlapping slots.
7. **TEST 7A:** Status transition `CONFIRMED` $\rightarrow$ `IN_PROGRESS`.
8. **TEST 7B:** Status transition `IN_PROGRESS` $\rightarrow$ `COMPLETED`.
9. **TEST 8:** Appointment cancellation workflow with cancellation reason.
10. **TEST 9:** Row-level concurrency lock (`SELECT ... FOR UPDATE`) in transaction.
11. **TEST 10:** Transaction rollback integrity on failure.
12. **TEST 11:** Least-privilege DDL denial (`DROP TABLE` denied with Error 1142).

**Appointment Service Test Result:** 11 / 11 Passed (100%).

