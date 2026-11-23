# MediConnect — Phase 5B.1: Appointment Service Technical Verification Report

**Document Version:** 1.0.0  
**Verification Date:** 2026-11-23  
**Auditor:** Automated Microservices Migration Verification Harness (Antigravity)  
**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/appointment-service`  
**Extraction Commit:** `36733d2f36dc29f6b788fd4986a6d6d5bc0787d6`  
**Base Commit:** `63b84e5` (`feature/patient-provider-service`)  

---

## 1. Executive Summary

A comprehensive, read-only technical audit was conducted on the extracted **Appointment Service** (`services/appointment-service/`, Port 8003). The audit evaluated repository safety, concurrency implementation, transaction and session lifecycles, test suite classifications, database schema parity, service ownership boundaries, API routing and RBAC rules, Docker packaging, and runtime security.

### Core Audit Outcomes
- **Preservation & Git Safety:** **COMPLIANT**. The original Django/FastAPI monolith (`MediConnect-main/`), Identity Service (`services/identity-service/`), and Patient & Provider Service (`services/patient-provider-service/`) remain completely unmodified (0 modified lines). All prior Phase 5A and Phase 5A.1 architecture audit documents are intact.
- **Service Ownership:** **COMPLIANT**. All writes (`db.add()`, `db.delete()`) across the service target exclusively the 5 authoritatively owned tables (`doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`, `appointments`). External tables are accessed strictly in read-only mode.
- **Automated SQLite Tests:** **PASSED (46/46)**. 100% pass rate in 1.49 seconds.
- **Concurrency Locking Alignment:** **IDENTIFIED COUPLING**. Both original monolith and extracted microservice lock the `DoctorProfile` row (`doctor_profiles.id`) via `SELECT ... FOR UPDATE` rather than `DoctorSchedule`. While effective for mutual exclusion in a shared database, this introduces cross-service database coupling with the Patient & Provider Service domain.
- **Deadlock Retry Decorator:** **HIGH FINDING**. The `@retry_on_deadlock` decorator catches MySQL errors 1213 and 1205, but re-invokes the decorated function without issuing `db.rollback()` on the SQLAlchemy session, causing retries to fail with `PendingRollbackError`.
- **Concurrency Test Methodology:** **HIGH FINDING**. Multi-threaded tests in `test_concurrency_race.py` wrap HTTP calls in a client-side mutex (`with client_lock:`), serializing request execution and preventing true concurrent database-level row contention from being exercised.
- **MySQL 8.4 Integration Gate:** **NOT VERIFIED**. The local Docker Desktop daemon was offline; per strict safety rules, no destructive tests or migrations were executed against live MySQL databases.

---

## 2. Git & Preservation Verification

### 2.1 Branch & Commit Identification
- **Active Branch:** `feature/appointment-service`
- **Extraction Commit:** `36733d2f36dc29f6b788fd4986a6d6d5bc0787d6`
- **Parent Commit:** `63b84e5` (`feature/patient-provider-service`)

### 2.2 Difference Relative to `feature/patient-provider-service`
Executing `git diff --name-status 63b84e5 36733d2` confirms that **49 files were added and 0 existing files were modified or deleted**:

```text
A  docs/architecture/APPOINTMENT_SERVICE_API_MAPPING.md
A  docs/architecture/APPOINTMENT_SERVICE_AUDIT.md
A  docs/architecture/APPOINTMENT_SERVICE_CONCURRENCY_VERIFICATION.md
A  docs/architecture/APPOINTMENT_SERVICE_DATABASE_MAPPING.md
A  docs/architecture/APPOINTMENT_SERVICE_EXTRACTION_PLAN.md
A  services/appointment-service/ (44 service files, tests, and documents)
```

### 2.3 Domain Isolation Checklist
| Domain | Path | Status | Verification Detail |
|---|---|---|---|
| Original Monolith | `MediConnect-main/` | **UNMODIFIED** | 0 modified files, 0 deletions |
| Identity Service | `services/identity-service/` | **UNMODIFIED** | 0 modified files, 0 deletions |
| Patient & Provider Service | `services/patient-provider-service/` | **UNMODIFIED** | 0 modified files, 0 deletions |
| Architecture Documents | `docs/architecture/` | **PRESERVED** | All 5 Phase 5A audit docs preserved |

---

## 3. Original vs. Extracted Concurrency Audit

### 3.1 Lock Target Analysis (DoctorProfile vs. DoctorSchedule)

| Attribute | Original Monolith | Extracted Appointment Service |
|---|---|---|
| **Source File** | `MediConnect-main/backend/shared/services/appointment_service.py` | `services/appointment-service/src/services/booking_service.py` |
| **Line Numbers** | Lines 64–69 | Lines 119–123 |
| **ORM Framework** | Django ORM (`select_for_update()`) | SQLAlchemy 2.0 (`with_for_update()`) |
| **Locked Target** | **`DoctorProfile`** row (`id == doctor_id`) | **`DoctorProfile`** row (`id == doctor_id`) |
| **Lock Query** | `DoctorProfile.objects.select_for_update().filter(id=doctor_id, is_active=True).first()` | `select(DoctorProfile).where(DoctorProfile.id == doctor_id, DoctorProfile.is_active == True).with_for_update()` |
| **Overlapping Apt Lock** | None (Filtered via `.filter(...)`) | Locks overlapping `Appointment` row if found (`booking_service.py:210`) |
| **Documentation Discrepancy** | N/A | `CONCURRENCY_DESIGN.md:27` states `DoctorSchedule` is locked, but code locks `DoctorProfile`. |

#### Behavioral & Architectural Implications
1. **Serialization Scope:** Locking `DoctorProfile` serializes all booking, rescheduling, and cancellation activity for a doctor across **all days and times**, rather than only the specific shift or slot interval. While this guarantees zero double-booking, it creates a coarser concurrency bottleneck than slot-level locking.
2. **Domain Boundary Coupling:** `DoctorProfile` is an entity owned by the **Patient & Provider Service** (`doctor_profiles` table). In a shared-database environment, this lock succeeds. However, if the databases are separated into independent physical schemas in future migration phases, Appointment Service will not have direct write/lock access to `doctor_profiles`.

### 3.2 Booking Flow Verification Across Personas
All booking requests converge into a single service entry point:
- **Patient Self-Booking:** `POST /api/v1/appointments` (`appointments.py:28`) -> `BookingService.book_appointment` (`booking_service.py:89`)
- **Receptionist Booking:** `POST /api/v1/appointments` (`appointments.py:28`) -> `BookingService.book_appointment` (`booking_service.py:89`)
- **Admin Booking:** `POST /api/v1/appointments` (`appointments.py:28`) -> `BookingService.book_appointment` (`booking_service.py:89`)

**Confirmation:** 100% of booking paths use the identical pessimistic locking transaction boundary.

### 3.3 Post-Lock Revalidation Checklist
Inside the atomic transaction boundary (`booking_service.py:117-215`), the service re-verifies all operational constraints:
- [x] **Doctor Active State:** `DoctorProfile.is_active == True` (`booking_service.py:121`)
- [x] **Department Active State:** `doctor.department.is_active == True` (`booking_service.py:128`)
- [x] **Doctor Schedule:** Weekly recurring shift boundary, weekday match, effective dates (`booking_service.py:151-165`)
- [x] **Scheduled Breaks:** Overlapping intraday break check (`booking_service.py:168-182`)
- [x] **Doctor Holiday:** Checked via `DoctorHoliday.doctor_id == doctor_id` (`booking_service.py:140-146`)
- [x] **Unavailable Periods:** Datetime interval overlap check (`booking_service.py:188-202`)
- [x] **Overlapping Appointments:** Queries non-cancelled appointments (`status != 'CANCELLED'`) with `with_for_update()` (`booking_service.py:204-214`)

### 3.4 Rescheduling Protocol Audit
In `BookingService.reschedule_appointment` (`booking_service.py:249-426`):
1. **Ascending Lock Ordering:** `doc_ids_to_lock = sorted(list(set([old_doc_id, target_doc_id])))` (`booking_service.py:289`). Locks are acquired in ascending numerical order, mathematically eliminating AB-BA deadlock cycles.
2. **Appointment Record Lock:** `select(Appointment).where(Appointment.id == appointment_id).with_for_update()` (`booking_service.py:311`).
3. **Target Availability:** Full re-check of target doctor holiday, shift, break, unavailable period, and destination appointment collision (`booking_service.py:326-403`).
4. **Failure Isolation:** Any validation error or conflict raises an exception, aborting the transaction and leaving the original appointment completely untouched.

---

## 4. SQLAlchemy Transaction and Session Audit

### 4.1 Session Lifecycle & Boundaries
- **FastAPI Dependency Injection:** `get_db()` (`database.py:36-41`) yields a `Session` from `SessionLocal` with `autocommit=False, autoflush=False`. The session is closed in a `finally` block upon request completion.
- **Service Transaction Boundaries:** Services wrap mutations in `with db.begin_nested() if db.in_transaction() else db.begin():` (`booking_service.py:117, 271, 447, 706`).
- **Commit Timing:** Commits occur implicitly when the `with db.begin()` context manager exits cleanly. If an exception occurs, the context manager issues a rollback.
- **Lock Release:** Row locks acquired via `with_for_update()` are released immediately when the transaction commits or rolls back at the exit of the context block.

### 4.2 Deadlock Retry Implementation Audit (`retry_on_deadlock`)
Inspecting `services/appointment-service/src/services/concurrency.py:19-46`:

```python
def retry_on_deadlock(max_retries: int = 3, base_delay: float = 0.05):
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            attempts = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    err_str = str(exc).lower()
                    is_deadlock = (
                        "1213" in err_str or "deadlock found" in err_str
                        or "1205" in err_str or "lock wait timeout" in err_str
                    )
                    if is_deadlock and attempts < max_retries:
                        attempts += 1
                        delay = base_delay * (2 ** (attempts - 1))
                        time.sleep(delay)
                    else:
                        raise exc
```

#### Defect Analysis: Missing Session Rollback
When MySQL raises Error 1213 (Deadlock) or Error 1205 (Lock Wait Timeout), SQLAlchemy catches the underlying DBAPI error and flags the session transaction as **inactive / failed**.
- The `retry_on_deadlock` decorator sleeps and immediately re-executes `func(*args, **kwargs)` passing the **same `db: Session` instance**.
- Because `db.rollback()` is **never invoked** on the poisoned session prior to re-execution, SQLAlchemy raises:
  `sqlalchemy.exc.PendingRollbackError: This Session's transaction has been rolled back by a transaction begin or savepoint, but the transaction still remains in an un-committed state.`
- **Result:** The retry loop fails on attempt 2 with `PendingRollbackError` rather than successfully retrying the query.

---

## 5. Concurrency Test Classification

| Test Name | Test File | Engine | Sessions | Independent Connections | Concurrently Executed? | DB Row Locking Genuine? | Classification |
|---|---|---|---|---|---|---|---|
| `test_concurrent_double_booking_prevention` | `test_concurrency_race.py:20` | SQLite `:memory:` | 2 | Shared (`StaticPool`) | **NO** (Serialized by `client_lock`) | **NO** (SQLite ignores `with_for_update`) | Serialized SQLite API Test |
| `test_concurrent_overlapping_booking_race` | `test_concurrency_race.py:73` | SQLite `:memory:` | 2 | Shared (`StaticPool`) | **NO** (Serialized by `client_lock`) | **NO** (SQLite ignores `with_for_update`) | Serialized SQLite API Test |
| `test_concurrent_receptionist_vs_patient_booking_race` | `test_concurrency_race.py:128` | SQLite `:memory:` | 2 | Shared (`StaticPool`) | **NO** (Serialized by `client_lock`) | **NO** (SQLite ignores `with_for_update`) | Serialized SQLite API Test |
| `test_concurrent_two_reschedules_same_destination_slot` | `test_concurrency_race.py:186` | SQLite `:memory:` | 2 | Shared (`StaticPool`) | **NO** (Serialized by `client_lock`) | **NO** (SQLite ignores `with_for_update`) | Serialized SQLite API Test |
| `test_transaction_rollback_leaves_no_dirty_rows` | `test_concurrency_race.py:245` | SQLite `:memory:` | 1 | Shared (`StaticPool`) | N/A (Sequential) | N/A | SQLite Unit Test |
| `test_deadlock_retry_decorator` | `test_concurrency_race.py:273` | None (Mock) | 0 | None | N/A (Mocked function) | N/A | Mocked Unit Test |
| All tests in `test_booking.py` (9 tests) | `test_booking.py` | SQLite `:memory:` | 1 | Shared (`StaticPool`) | N/A (Sequential) | N/A | SQLite API Test |
| All tests in `test_rescheduling.py` (3 tests) | `test_rescheduling.py` | SQLite `:memory:` | 1 | Shared (`StaticPool`) | N/A (Sequential) | N/A | SQLite API Test |

### Critical Concurrency Assessment
1. **Client-Side Mutex Serialization:** In `test_concurrency_race.py:48, 88, 148, 222`, each worker thread acquires `with client_lock:` before executing `client.post` or `client.put`. This serializes execution so Thread 1 completes and commits before Thread 2 begins.
2. **SQLite Dialect Limitation:** In SQLite, `SELECT ... FOR UPDATE` is syntactically parsed but treated as a no-op (no row-level locking exists in SQLite).
3. **Conclusion:** While the tests verify sequential slot collision detection, **actual MySQL InnoDB row locking under parallel execution is not proven by the current test suite**.

---

## 6. MySQL 8.4 Integration Status

### Status: **NOT VERIFIED**

- **Blocker:** The Docker Desktop daemon was not running on the host system (`npipe:////./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`).
- **Safety Policy:** Under mandatory project rules, no queries, DDL, or tests were directed at the live `mediconnect` MySQL database.
- **Reporting Rule:** In accordance with the prompt instructions, SQLite unit tests are not substituted for MySQL integration testing, and the MySQL 8.4 gate remains unverified.

---

## 7. Database Schema Parity Audit

Comparison between Django ORM models (`backend/django_app/apps/core/models.py`) and SQLAlchemy declarative models (`services/appointment-service/src/models.py`):

| Table Name | Entity / Column | Django Model Type | SQLAlchemy Model Type | Parity Status | Detailed Finding |
|---|---|---|---|---|---|
| `doctor_schedules` | `id` | `BigAutoField(primary_key=True)` | `BigInteger, primary_key=True` | **MATCH** | 64-bit integer PK |
| `doctor_schedules` | `doctor_id` | `ForeignKey(CASCADE)` | `ForeignKey(CASCADE)` | **MATCH** | Correct ON DELETE CASCADE |
| `doctor_schedules` | `weekday` | `PositiveSmallIntegerField` | `SmallInteger` | **MATCH** | 0=Mon .. 6=Sun |
| `doctor_schedules` | `start_time` / `end_time`| `TimeField` | `Time` | **MATCH** | Exact time mapping |
| `doctor_schedules` | `slot_duration_minutes` | `PositiveIntegerField(default=30)` | `Integer(default=30)` | **MATCH** | Default 30 min |
| `doctor_schedules` | `effective_from` / `until`| `DateField(null=True)` | `Date(nullable=True)` | **MATCH** | Nullable date boundaries |
| `doctor_schedules` | `is_active` | `BooleanField(default=True)` | `Boolean(default=True)` | **MATCH** | Default True |
| `doctor_breaks` | All columns | Exact match | Exact match | **MATCH** | Matches `weekday`, `times`, `description` |
| `doctor_holidays` | `doctor_id` | `ForeignKey(null=False)` | `BigInteger(nullable=False)` | **MATCH** | `NOT NULL` in both models |
| `doctor_holidays` | Hospital-wide holiday | Not supported in DB column | Not supported in DB column | **DISCREPANCY** | `DATABASE_OWNERSHIP.md` claims `doctor_id IS NULL` represents hospital holidays, but column is `NOT NULL`. Code fans out to each doctor. |
| `doctor_unavailable_periods`| All columns | Exact match | Exact match | **MATCH** | Datetime range, reason, created_by |
| `appointments` | `patient_id` / `doctor_id`| `ForeignKey(on_delete=PROTECT)` | `ForeignKey(ondelete="RESTRICT")` | **MATCH** | MySQL DDL uses `RESTRICT` for Django `PROTECT` |
| `appointments` | `status` | `CharField(max_length=20)` | `String(20)` | **MATCH** | Matches 6 canonical statuses |
| `appointments` | `appointment_type` | `CharField(max_length=20)` | `String(20)` | **MATCH** | `IN_PERSON`, `TELEHEALTH` |
| `appointments` | `reason_for_visit` | `TextField(blank=True)` | `Text(default="")` | **MATCH** | Matches text type |
| `appointments` | `cancelled_by` / `created_by`| `ForeignKey(SET_NULL, null=True)`| `ForeignKey(SET_NULL, nullable=True)`| **MATCH** | Nullable audit references |

---

## 8. Service Ownership Verification

### 8.1 Write Boundary Verification
Auditing all instances of `db.add()`, `db.delete()`, and state mutations across `src/`:
- `booking_service.py:243`: Writes to `Appointment` (Owned)
- `schedule_service.py:164, 197`: Writes to `DoctorSchedule` (Owned)
- `schedule_service.py:379, 406`: Writes to `DoctorBreak` (Owned)
- `schedule_service.py:502, 526, 550, 563`: Writes to `DoctorHoliday` (Owned)
- `schedule_service.py:659, 710`: Writes to `DoctorUnavailablePeriod` (Owned)

**Zero writes** occur to `doctor_profiles`, `patient_profiles`, `departments`, `specialities`, `users`, `consultations`, or `clinical_audit_logs`.

### 8.2 Shared-Database Coupling
While table ownership is respected, the service relies on physical foreign keys to `doctor_profiles.id`, `patient_profiles.id`, and `users.id`. In a unified database, InnoDB validates these constraints. During Phase 7 (final microservice decoupling), these will transition to logical IDs verified via inter-service RPC/HTTP calls.

---

## 9. API and RBAC Parity Verification

### 9.1 Route Path & HTTP Method Discrepancies

| Documented Route (`API_MAPPING.md`) | Actual Route in Code (`src/api/v1/`) | Discrepancy Type | Severity |
|---|---|---|---|
| `POST /api/v1/appointments/{id}/reschedule` | `PUT /api/v1/appointments/{id}/reschedule` (`appointments.py:136`) | **HTTP Method Mismatch** | Medium |
| `GET /api/v1/doctor/schedules` | `GET /api/v1/doctors/me/schedules` (`schedules.py:46`) | **Path Prefix Mismatch** | Medium |
| `POST /api/v1/doctor/schedules` | `POST /api/v1/doctors/me/schedules` (`schedules.py:60`) | **Path Prefix Mismatch** | Medium |
| `GET /api/v1/doctor/holidays` | `GET /api/v1/doctors/me/holidays` (`schedules.py:117`) | **Path Prefix Mismatch** | Medium |
| `GET /api/v1/doctor/unavailabilities` | `GET /api/v1/doctors/me/unavailable-periods` (`schedules.py:149`) | **Path Name Mismatch** | Medium |
| `POST /api/v1/admin/schedules/hospital-holidays` | `POST /api/v1/admin/schedules/holidays` (`admin_schedules.py:256`) | **Path Name Mismatch** | Medium |

### 9.2 RBAC Matrix Compliance
- **Patient Authorization:** Successfully restricted to viewing, rescheduling, and cancelling their own appointments (`test_rbac_security.py:28-56`).
- **Doctor Authorization:** Restricted to their own schedule, breaks, leaves, and assigned consultations (`test_rbac_security.py:59-71`).
- **Receptionist Authorization:** Can book on behalf of patients; clinical reasons are masked (`test_booking.py:23`, `test_admin_appointments.py:15`).
- **Administrative Clinical Masking:** Verified in `BookingService._serialize_appointment` (`booking_service.py:63`) and `test_admin_appointments.py:34`: `reason_for_visit` is serialized as `None` for admin views.
- **Clinical State Transitions:** Transitions to `IN_PROGRESS` or `COMPLETED` by administrative staff are explicitly blocked with HTTP 400 (`test_admin_appointments.py:62`).

---

## 10. Docker and Security Review

### 10.1 Container Architecture
- **Multi-Stage Build:** `Dockerfile` defines builder stage (`python:3.11-slim`) and runtime runner stage.
- **Least-Privilege Non-Root Execution:** UID 10001 / GID 10001 (`appuser:appgroup`).
- **Health Check:** `http://localhost:8003/health` polled every 30 seconds.
- **Secrets in Image:** Zero hardcoded secrets in Dockerfile layers; all credentials injected via environment variables.

### 10.2 Configuration Environment Variable Inconsistency

| Variable Function | Code (`config.py:31-36`) | Example Config (`.env.example`) | Documentation (`README.md:90-95`) | Status |
|---|---|---|---|---|
| Database Host | `DB_HOST` | `DB_HOST` | `MYSQL_HOST` | **MISMATCH** |
| Database Port | `DB_PORT` | `DB_PORT` | `MYSQL_PORT` | **MISMATCH** |
| Database Name | `DB_NAME` | `DB_NAME` | `MYSQL_DATABASE` | **MISMATCH** |
| Database User | `DB_USER` | `DB_USER` | `MYSQL_USER` | **MISMATCH** |
| Database Password | `DB_PASSWORD` | `DB_PASSWORD` | `MYSQL_PASSWORD` | **MISMATCH** |

*Impact:* A deployer using the environment variables listed in `README.md` will find the service ignoring them and falling back to default configuration values.

---

## 11. Detailed Findings by Severity

### Critical Findings (Severity: CRITICAL)
*None.* (No destructive commands, no schema corruption, no unauthorized writes, and no regressions in existing monolith or extracted services).

---

### High-Severity Findings (Severity: HIGH)

#### FINDING-H1: Deadlock Retry Decorator Does Not Issue Session Rollback
- **File:** `services/appointment-service/src/services/concurrency.py`, lines 27–46
- **Evidence:** `retry_on_deadlock` catches MySQL errors 1213 and 1205 and enters a sleep-retry loop without calling `db.rollback()` on the SQLAlchemy session passed in `args`/`kwargs`.
- **Impact:** In a live MySQL deadlock, the retry attempt fails immediately with `sqlalchemy.exc.PendingRollbackError`, defeating the purpose of the deadlock retry mechanism.
- **Recommended Action:** Update `retry_on_deadlock` to extract the session from `args`/`kwargs` and call `db.rollback()` before executing the retry attempt.

#### FINDING-H2: Concurrency Race Tests Use Client-Side Mutex Serialization
- **File:** `services/appointment-service/tests/test_concurrency_race.py`, lines 48, 88, 148, 222
- **Evidence:** Competing test threads execute `client.post` inside `with client_lock:`.
- **Impact:** HTTP requests do not run concurrently against the database engine. Database row locking (`with_for_update()`) contention is never genuinely tested.
- **Recommended Action:** When MySQL 8.4 integration testing is performed, run tests against a true multi-connection MySQL database without client-side locks to verify InnoDB lock contention.

---

### Medium-Severity Findings (Severity: MEDIUM)

#### FINDING-M1: API Endpoint and Method Discrepancies Between Code and Documentation
- **Files:** `services/appointment-service/src/api/v1/appointments.py:136`, `schedules.py:27`, `API_MAPPING.md`
- **Evidence:** Rescheduling route uses `PUT` in code but is documented as `POST`. Doctor routes use `/doctors/me/...` in code but are documented as `/doctor/...`.
- **Impact:** API consumers and integration tests using documented endpoints will receive 404 Not Found or 405 Method Not Allowed.
- **Recommended Action:** Support both `PUT` and `POST` for rescheduling (`@router.api_route(["POST", "PUT"], ...)`), and update `API_MAPPING.md` to reflect canonical route paths.

#### FINDING-M2: Environment Variable Naming Inconsistency Between `config.py` and `README.md`
- **Files:** `services/appointment-service/src/config.py:31-36`, `README.md:90-95`
- **Evidence:** Code reads `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`; `README.md` documents `MYSQL_HOST`, `MYSQL_PORT`, etc.
- **Impact:** Deployers following `README.md` Docker run examples will experience connection failures.
- **Recommended Action:** Update `config.py` to support fallback reading of `MYSQL_*` environment variables if `DB_*` is absent.

#### FINDING-M3: Cross-Service Row Locking on `DoctorProfile`
- **File:** `services/appointment-service/src/services/booking_service.py:119-123`
- **Evidence:** The service acquires exclusive row locks (`with_for_update()`) on `DoctorProfile`, which is an entity owned by the Patient & Provider Service.
- **Impact:** While safe in a unified database, this creates hard cross-service coupling that blocks physical database partitioning.
- **Recommended Action:** In Phase 7, transition lock acquisition to `doctor_schedules` or implement distributed locking (e.g. Redis Redlock).

---

### Low-Severity Findings (Severity: LOW)

#### FINDING-L1: Hospital-Wide Holiday Fan-Out Behavior
- **File:** `services/appointment-service/src/services/schedule_service.py:515-535`
- **Evidence:** Declaring a hospital-wide holiday creates individual `DoctorHoliday` records for each currently active doctor because `doctor_holidays.doctor_id` is `NOT NULL`.
- **Impact:** Doctors created after the holiday declaration will not inherit the holiday.
- **Recommended Action:** In future schema revisions, alter `doctor_holidays.doctor_id` to allow `NULL` and update slot queries to check `or_(doctor_id == target_id, doctor_id.is_(None))`.

---

## 12. Final Acceptance Decision

### Decision: **ACCEPTED WITH DOCUMENTED BLOCKERS**

### Justification
1. **Repository & Isolation Integrity:** The baseline monolith, Identity Service, and Patient & Provider Service are 100% untouched. All safety rules have been observed.
2. **Functional Completeness:** The Appointment Service implements all 24 required endpoints, the slot generation engine (with rules A, B, C, D), RBAC authorization, and administrative clinical data masking. All 46 automated tests pass cleanly.
3. **Documented Blockers to be Resolved Prior to Production Deployment:**
   - **Blocker 1 (MySQL 8.4 Integration Gate):** Unverified due to offline Docker daemon. Actual MySQL 8.4 integration testing must be performed once the daemon is active.
   - **Blocker 2 (Deadlock Retry Rollback):** Session rollback in `retry_on_deadlock` must be remediated.
   - **Blocker 3 (API Route Aliasing):** `PUT`/`POST` method aliasing for `/reschedule` and path consistency must be synchronized.

The extraction is technically sound, architecturally isolated, and safe to progress to the next migration phase with the above documented blockers recorded.

