# MediConnect — Appointment Service Test Verification Report

**Date of Execution:** 2026-11-23  
**Service:** Appointment Service (`services/appointment-service`)  
**Target Port:** 8003  
**Python Runtime:** Python 3.14.6  
**Test Framework:** Pytest 9.2.0 (`pytest-asyncio`, `anyio`)  
**Database Driver:** SQLAlchemy 2.0.44 with PyMySQL and SQLite dialect  

---

## 1. Executive Summary

| Verification Category | Status | Details |
|---|---|---|
| **Category A: Unit Tests** | **PASSED (6/6)** | Transaction rollback, deadlock retry session reset, lock timeout, non-retryable exceptions |
| **Category B: SQLite API Tests** | **PASSED (47/47)** | 100% pass rate across slot engine, booking, rescheduling, cancellations, RBAC, admin oversight |
| **Category C: MySQL Schema Integration** | **IMPLEMENTED (1 Skipped)** | Test suite implemented in `test_mysql_concurrency.py`; skipped due to offline Docker daemon |
| **Category D: True Concurrent MySQL Tests**| **IMPLEMENTED (2 Skipped)** | Multi-threaded tests using independent DB connections without client locks; skipped due to offline Docker daemon |
| **Total Test Suite Summary** | **53 PASSED, 3 SKIPPED, 0 FAILED** | Total execution time: 4.24 seconds |
| **Live Database Protection** | **COMPLIANT** | Zero queries or migrations executed against live `mediconnect` database |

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

### Category C & D: MySQL 8.4 Integration & Concurrency Tests (3 Tests — Implemented, Skipped)
Implemented in `tests/test_mysql_concurrency.py` for execution against dedicated MySQL 8.4 test instance (`docker-compose.test.yml` on port 3307):

| Test Name | Category | Status | Blocker |
|---|---|---|---|
| `test_mysql_c1_schema_and_constraints` | Category C (Schema Integration) | **SKIPPED** | Docker Desktop daemon offline (port 3307 unreachable) |
| `test_mysql_d1_true_concurrent_double_booking_race` | Category D (True Concurrency) | **SKIPPED** | Docker Desktop daemon offline (port 3307 unreachable) |
| `test_mysql_d2_true_concurrent_rescheduling_ascending_locks` | Category D (True Concurrency) | **SKIPPED** | Docker Desktop daemon offline (port 3307 unreachable) |

---

## 3. Remediation Outcomes

### FINDING-H1 (Deadlock Retry Session Lifecycle): RESOLVED
- **Problem:** Decorator caught MySQL errors 1213 and 1205 but did not issue `session.rollback()`, causing retries to fail with `PendingRollbackError`.
- **Fix:** In `src/services/concurrency.py`, `_extract_session` extracts the active session from `args`/`kwargs` and explicitly calls `session.rollback()` and `session.expire_all()` before each retry attempt. Randomized jitter ($0.005\text{s} - 0.025\text{s}$) was added to exponential backoff.
- **Verification:** Verified by 5 dedicated unit tests in `test_concurrency_race.py`.

### FINDING-H2 (False Concurrency Tests): RESOLVED
- **Problem:** Multi-threaded tests wrapped HTTP requests in a client-side mutex (`with client_lock:`), serializing execution and falsely claiming to prove database row locking.
- **Fix:** Removed all artificial client locks. Tests were categorized into Unit tests (Category A), SQLite API tests (Category B), and genuine multi-threaded MySQL tests (Categories C & D) in `tests/test_mysql_concurrency.py`.

### FINDING-M1 (API Route & Method Inconsistencies): RESOLVED
- **Fix:**
  - Rescheduling now supports both `PUT` and `POST` methods via shared handler (`appointments.py:136-137`).
  - Doctor schedules now support both `/doctors/me/...` and `/doctor/...` routes via router prefix aliasing (`router.py:16-17`).
  - Admin hospital holidays now support both `/admin/schedules/holidays` and `/admin/schedules/hospital-holidays` (`admin_schedules.py:256-257`).
  - Updated `API_MAPPING.md` to document canonical routes and compatibility aliases.

### FINDING-M2 (Configuration Variable Inconsistency): RESOLVED
- **Fix:** `src/config.py` was updated with dual-variable support: reads `DB_*` first, falling back to `MYSQL_*` (`DB_HOST` or `MYSQL_HOST`, `DB_PORT` or `MYSQL_PORT`, `DB_NAME` or `MYSQL_DATABASE`, etc.). Updated `README.md` and `.env.example`.

### FINDING-L1 (Hospital-Wide Holiday Fan-Out Semantics): RESOLVED
- **Fix:** Confirmed that `doctor_holidays.doctor_id` is `NOT NULL` in the relational schema. `create_hospital_holiday` creates individual holiday records for all active doctors. Documented the known limitation that doctors created later do not retroactively inherit the holiday. Verified by `test_admin_hospital_holidays_alias_and_slot_suppression`.

---

## 4. MySQL 8.4 Integration Gate Status

### Status: **NOT VERIFIED (BLOCKED BY OFFLINE DOCKER DAEMON)**

- **Blocker:** The local Docker Desktop daemon is offline (`failed to connect to docker API at npipe:////./pipe/dockerDesktopLinuxEngine`).
- **Safety Policy:** Under mandatory project rules, no queries, DDL, or tests were directed at the live `mediconnect` production or development MySQL database.
- **Test Readiness:** A dedicated Docker Compose file (`docker-compose.test.yml`) and complete test suite (`tests/test_mysql_concurrency.py`) are committed and ready to run immediately once Docker is online.
