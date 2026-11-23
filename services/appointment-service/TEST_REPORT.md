# MediConnect — Appointment Service Test Verification Report

**Date of Execution:** 2026-11-23  
**Service:** Appointment Service (`services/appointment-service`)  
**Target Port:** 8003  
**Python Runtime:** Python 3.14.6  
**Test Framework:** Pytest 9.2.0 (`pytest-asyncio`, `anyio`)  
**Database Driver:** SQLAlchemy 2.0.44 with PyMySQL and SQLite dialect  
**MySQL Server Version:** MySQL Community Server 8.4.13 (Oracle Linux 9)
**MySQL Host / Port:** 127.0.0.1:3307 (Dedicated Isolated Container)
**MySQL Database:** `mediconnect_appointment_test`

---

## 1. Executive Summary

| Verification Category | Status | Details |
|---|---|---|
| **Category A: Unit Tests** | **PASSED (6/6)** | Transaction rollback, deadlock retry session reset, lock timeout, non-retryable exceptions |
| **Category B: SQLite API Tests** | **PASSED (47/47)** | 100% pass rate across slot engine, booking, rescheduling, cancellations, RBAC, admin oversight |
| **Category C: MySQL Schema & Integrity** | **PASSED (4/4)** | Verified table existence, physical foreign key RESTRICT/CASCADE, soft-cancellation retention, simulated deadlock retry |
| **Category D: True Concurrent MySQL Tests**| **PASSED (7/7)** | Real multi-threaded tests using independent DB connections without client locks across Scenarios A through G; real MySQL 1213 deadlock reproduction |
| **Total Appointment Service Suite** | **64 PASSED, 0 SKIPPED, 0 FAILED** | Total execution time: 2.99 seconds |
| **Identity Service Regression** | **31 PASSED, 0 FAILED** | Total execution time: 5.99 seconds |
| **Patient & Provider Service Regression** | **43 PASSED, 0 FAILED** | Total execution time: 1.61 seconds |
| **Repository Grand Total** | **138 PASSED, 0 SKIPPED, 0 FAILED** | 100% GREEN across all microservices |
| **Live Database Protection** | **COMPLIANT** | Zero queries or migrations executed against live Windows host database on port 3306 |

---

## 2. Four-Category Test Classification & Results

### Category A: Unit Tests (6 Tests — 100% Passing)
Direct function and service-level tests exercising database transaction lifecycles, deadlock retries, and error boundaries:

| Test Name | Test File | Engine | Status | Duration | Focus Area |
|---|---|---|---|---|---|
| `test_transaction_rollback_leaves_no_dirty_rows` | `test_concurrency_race.py:38` | SQLite `:memory:` | **PASSED** | 0.08s | Mid-flight error rolls back with 0 dirty rows |
| `test_deadlock_retry_success_after_failure_with_session_rollback` | `test_concurrency_race.py:66` | SQLite `:memory:` | **PASSED** | 0.03s | MySQL Error 1213 catches, rolls back session, cleans transaction, and succeeds on attempt 2 without PendingRollbackError |
| `test_deadlock_retry_lock_timeout_1205` | `test_concurrency_race.py:98` | SQLite `:memory:` | **PASSED** | 0.02s | MySQL Error 1205 triggers clean retry |
| `test_deadlock_retry_non_retryable_exception_bubbles_immediately` | `test_concurrency_race.py:122` | SQLite `:memory:` | **PASSED** | 0.01s | Non-deadlock exceptions (ValueError) are never retried |
| `test_deadlock_retry_exhausted_raises_original_error` | `test_concurrency_race.py:146` | SQLite `:memory:` | **PASSED** | 0.03s | Exhausted retries re-raise original OperationalError |
| `test_deadlock_retry_no_duplicate_records` | `test_concurrency_race.py:170` | SQLite `:memory:` | **PASSED** | 0.04s | Exactly 1 appointment persisted after retry success |

### Category B: SQLite API & Functional Tests (47 Tests — 100% Passing)
Integration tests exercising the complete FastAPI HTTP request lifecycle with database sessions:

| Module | Tests | Status | Duration | Focus Area |
|---|---|---|---|---|
| `test_admin_appointments.py` | 3 | **PASSED** | 0.12s | Administrative oversight, clinical field masking, status transitions |
| `test_admin_schedules.py` | 4 | **PASSED** | 0.12s | Shift assignment, hospital-wide holidays, KPI aggregation, alias route |
| `test_booking.py` | 9 | **PASSED** | 0.28s | Atomic booking, duplicate rejection, break/holiday/inactive dept rejection |
| `test_cancellation.py` | 2 | **PASSED** | 0.08s | Immediate slot release, duplicate cancellation rejection |
| `test_concurrency_race.py` (API subset) | 4 | **PASSED** | 0.14s | Same-slot collision (409), overlapping collision (409), front-desk vs patient, reschedule collision |
| `test_health.py` | 3 | **PASSED** | 0.04s | Root metadata, `/health` liveness, `/ready` database readiness |
| `test_holidays_unavailability.py`| 3 | **PASSED** | 0.08s | Doctor leaves, unavailable periods, duplicate & overlap rejection |
| `test_rbac_security.py` | 4 | **PASSED** | 0.09s | Unauthenticated rejection, patient cross-access rejection, role boundaries |
| `test_rescheduling.py` | 4 | **PASSED** | 0.14s | Reschedule lifecycle, destination conflict rejection, old slot release, POST alias |
| `test_schedules_breaks.py` | 5 | **PASSED** | 0.12s | Weekly shift creation, break intermissions, shift overlap rejection, `/doctor` compat prefix |
| `test_slot_engine.py` | 6 | **PASSED** | 0.15s | Real-time interval calculation, past suppression, break & holiday exclusion |
| **Category B Subtotal** | **47** | **PASSED** | **1.26s** | **100% Passing** |

### Category C & D: Live MySQL 8.4 Integration & Concurrency Tests (11 Tests — 100% Passing)
Executed directly against the isolated MySQL 8.4 container (`mediconnect-appointment-test-mysql` on port 3307):

| Test Name | Category | Status | Duration | Focus Area & Verified Mechanism |
|---|---|---|---|---|
| `test_mysql_c1_schema_and_constraints` | Category C (Schema Integration) | **PASSED** | 0.02s | Proves physical existence of all 5 owned tables + referenced tables on MySQL 8.4 InnoDB |
| `test_mysql_c2_foreign_key_restricts_and_soft_cancellation` | Category C (Referential Integrity) | **PASSED** | 0.06s | Proves physical delete of doctor/patient fails with MySQL 1451 RESTRICT error; soft-cancellation updates status cleanly |
| `test_mysql_deadlock_retry_with_session_rollback` | Category C (Deadlock Retry) | **PASSED** | 0.08s | Proves `@retry_on_deadlock` catches simulated OperationalError, executes session rollback & expiration, and commits cleanly |
| `test_mysql_real_deadlock_1213_reproduced_and_retried` | Category C/D (Deadlock Recovery) | **PASSED** | 0.12s | **Genuine MySQL Error 1213 Reproduced:** Forces reverse-order row locks; caught by decorator, rolled back, and retried |
| `test_mysql_scenario_a_double_booking_race` | Category D (True Concurrency) | **PASSED** | 0.11s | **Scenario A:** 2 parallel threads simultaneously book same slot. Exactly 1 commits (CONFIRMED), 1 receives 409 Conflict |
| `test_mysql_scenario_b_overlapping_appointments_race` | Category D (True Concurrency) | **PASSED** | 0.09s | **Scenario B:** 2 parallel threads with overlapping windows (14:00-15:00 vs 14:30-15:30). Overlap rejected with 409 |
| `test_mysql_scenario_c_patient_vs_receptionist_race` | Category D (True Concurrency) | **PASSED** | 0.09s | **Scenario C:** Patient self-booking vs Front-desk phone booking race. Lock protects slot; exactly 1 commits |
| `test_mysql_scenario_d_concurrent_rescheduling_destination_conflict` | Category D (True Concurrency) | **PASSED** | 0.14s | **Scenario D:** 2 appointments reschedule into same slot. Exactly 1 succeeds; loser keeps original appointment |
| `test_mysql_scenario_e_cross_rescheduling_deterministic_lock_order` | Category D (True Concurrency) | **PASSED** | 0.15s | **Scenario E:** Doc 1 -> Doc 2 vs Doc 2 -> Doc 1 cross reschedule. Ascending ID lock order prevents AB-BA deadlocks; both succeed |
| `test_mysql_scenario_f_rollback_after_lock_acquisition` | Category D (Transaction Rollback) | **PASSED** | 0.08s | **Scenario F:** Controlled crash after row lock. Zero dirty records in MySQL; subsequent booking succeeds |
| `test_mysql_scenario_g_multiple_service_instances_separate_pools` | Category D (Multi-Instance Concurrency) | **PASSED** | 0.18s | **Scenario G:** 4 independent engines/pools compete for same slot. Exactly 1 commits, 3 receive 409. Relies 100% on MySQL InnoDB locks |
| **Category C & D Subtotal** | **11** | **PASSED** | **1.12s** | **100% Passing on MySQL 8.4** |

---

## 3. Remediation Outcomes & Concurrency Verification

### FINDING-H1 (Deadlock Retry Session Lifecycle): VERIFIED ON MYSQL 8.4
- **Problem:** Decorator caught MySQL errors 1213 and 1205 but did not issue `session.rollback()`, causing retries to fail with `PendingRollbackError`.
- **Fix:** In `src/services/concurrency.py`, `_extract_session` extracts the active session from `args`/`kwargs` and explicitly calls `session.rollback()` and `session.expire_all()` before each retry attempt. Randomized jitter ($0.005\text{s} - 0.025\text{s}$) was added to exponential backoff.
- **MySQL 8.4 Live Verification:**
  1. Simulated deadlock test verified clean rollback and commit on attempt 2.
  2. Genuine reverse-order lock test forced a real MySQL InnoDB Error 1213 deadlock (`OperationalError(1213, 'Deadlock found when trying to get lock; try restarting transaction')`), verified that the decorator intercepted the engine error, rolled back the session, backed off with jitter, and successfully committed on retry attempt 2!

### FINDING-H2 (False Concurrency Tests): VERIFIED ON MYSQL 8.4
- **Problem:** Multi-threaded tests wrapped HTTP requests in a client-side mutex (`with client_lock:`), serializing execution and falsely claiming to prove database row locking.
- **Fix:** Removed all artificial client locks. All Category D tests run parallel threads with independent `SessionLocal()` instances and separate MySQL TCP connections synchronized via `threading.Barrier`.
- **MySQL 8.4 Live Verification:**Scenario G proved that 4 separate SQLAlchemy engines with isolated connection pools competing for the exact same slot resolve via InnoDB row-level locking (`SELECT ... FOR UPDATE`), resulting in exactly 1 commit and 3 HTTP 409 Conflict rejections.

### FINDING-M1 (API Route & Method Inconsistencies): RESOLVED & VERIFIED
- Rescheduling supports both `PUT` and `POST` methods via shared handler (`appointments.py:136-137`).
- Doctor schedules support both `/doctors/me/...` and `/doctor/...` routes via router prefix aliasing (`router.py:16-17`).
- Admin hospital holidays support both `/admin/schedules/holidays` and `/admin/schedules/hospital-holidays` (`admin_schedules.py:256-257`).

### FINDING-M2 (Configuration Variable Inconsistency): RESOLVED & VERIFIED
- `src/config.py` verified with dual-variable support (`DB_HOST` or `MYSQL_HOST`, `DB_PORT` or `MYSQL_PORT`, `DB_NAME` or `MYSQL_DATABASE`, etc.).

### FINDING-M3 (DoctorProfile Lock Coupling): ARCHITECTURAL REVIEW COMPLETE
- Row locking on `doctor_profiles.id` verified operational during transitional shared-database phase.
- Distributed Redis Redlock migration path formalized for Phase 7 independent database split.

### FINDING-L1 (Hospital-Wide Holiday Fan-Out Semantics): RESOLVED & VERIFIED
- Verified that `doctor_holidays.doctor_id` is `NOT NULL` in the relational schema.
- Hospital-wide holidays correctly fan out to all active doctors.

---

## 4. Final MySQL 8.4 Integration Gate Status

### Status: **ACCEPTED — FULLY VERIFIED (OPTION A)**

- **Isolated Environment:** MySQL 8.4.13 container running on host port 3307 with database `mediconnect_appointment_test`.
- **Live Database Protection:** Verified that host port 3306 was untouched.
- **Verification Summary:** All 11 MySQL integration and concurrency tests passed with 0 failures and 0 skipped tests.
- **Regression Summary:** 138 passing tests across Identity Service, Patient & Provider Service, and Appointment Service.
