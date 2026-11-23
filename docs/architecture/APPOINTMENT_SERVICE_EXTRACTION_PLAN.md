# MediConnect — Appointment Service Extraction & Implementation Plan

**Document ID:** MEDICONNECT-ARCH-010  
**Revision:** 1.0 (Phase 5A Comprehensive Architecture Audit)  
**Phase:** Phase 5A — Extraction Roadmap & Implementation Specification  
**Status:** Audit Complete / Awaiting User Approval for Phase 5B Extraction  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Summary & Working Boundaries

This plan defines the step-by-step engineering roadmap for extracting the **Appointment Service** (`services/appointment-service`) as the third core microservice of the MediConnect platform, following the successful completion and verification of `identity-service` and `patient-provider-service`.

### Mandatory Git Safety & Non-Destructive Invariants
1. **Branching Strategy:**
   - Once authorized, implementation will begin on a new dedicated branch: `feature/appointment-service`, branched directly from `feature/patient-provider-service`.
   - All existing commits (`63b84e5`, `3b54b96`, `77672f2`, etc.) are preserved.
   - No rebases, squash-merges, or history rewriting.
2. **Zero Monolith Modification:**
   - The original monolithic codebase (`MediConnect-main/`), `identity-service`, and `patient-provider-service` remain 100% untouched.
3. **Database Safety:**
   - Do not alter the live or development MySQL schemas.
   - Do not drop or rename foreign keys or existing Django migration history.
4. **Stop Rule:**
   - **Phase 5A concludes upon submission of these planning documents.** No microservice application code will be created until explicit user authorization is granted for Phase 5B.

---

## 2. Target Microservice Architecture & Directory Layout

The service will be constructed inside `services/appointment-service/` with an independent FastAPI application, SQLAlchemy 2.0 data layer, Pydantic v2 schemas, concurrency booking engine, and complete test suite.

```
services/appointment-service/
├── Dockerfile                      # Non-root distroless/slim production Dockerfile
├── requirements.txt                # Pinned dependencies (FastAPI, SQLAlchemy, PyMySQL, Cryptography)
├── README.md                       # Comprehensive service documentation & operational runbook
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI application factory, middleware, CORS, routers
│   ├── config.py                   # Pydantic Settings (DB URLs, JWT secret, ports, log level)
│   ├── database.py                 # SQLAlchemy engine, sessionmaker, base declarative class
│   ├── dependencies/
│   │   ├── __init__.py
│   │   ├── auth.py                 # JWT decoding, user extraction, RBAC enforcement
│   │   └── database.py             # get_db session dependency
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py                 # PK_BIGINT (cross-engine SQLite/MySQL compatibility)
│   │   ├── schedule.py             # DoctorSchedule, DoctorBreak, DoctorHoliday, DoctorUnavailablePeriod
│   │   ├── appointment.py          # Appointment model (matches MySQL DDL exactly)
│   │   └── foreign_views.py        # Read-only SQLAlchemy models for cross-service tables
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── scheduling.py           # Schedules, breaks, holidays, unavailabilities, slot contracts
│   │   └── admin_appointments.py   # Admin pagination, audit history, KPIs, status update
│   ├── services/
│   │   ├── __init__.py
│   │   ├── concurrency.py          # Row-level locking & ordered lock acquisition helpers
│   │   ├── slot_engine.py          # Real-time bookable slot calculation engine
│   │   ├── booking_service.py      # Atomic booking, rescheduling, and cancellation logic
│   │   └── schedule_service.py     # Working schedule shifts, breaks, holidays, unavailabilities
│   └── api/
│       ├── __init__.py
│       └── v1/
│           ├── __init__.py
│           ├── router.py           # Consolidated API v1 APIRouter
│           ├── appointments.py     # Core booking, listing, detail, reschedule, cancel
│           ├── availability.py     # Public real-time slot generation endpoint
│           ├── schedules.py        # Doctor self-service schedules, breaks, holidays, unavailabilities
│           ├── admin_appointments.py # Admin appointment oversight, KPIs, status state machine
│           └── admin_schedules.py  # Admin schedule oversight, hospital-wide holidays, KPI summary
└── tests/
    ├── __init__.py
    ├── conftest.py                 # Isolated SQLite/MySQL fixtures, JWT generator, test seed data
    ├── test_health.py              # Health (/health) and readiness (/ready) probe tests
    ├── test_slot_engine.py         # Slot generation: working hours, breaks, holidays, past exclusions
    ├── test_booking_concurrency.py # CRITICAL: Concurrent double-booking prevention under load
    ├── test_appointment_lifecycle.py # Booking, confirmation, status checks
    ├── test_reschedule_cancel.py   # Rescheduling slot transfer, cancellation immediate slot release
    ├── test_doctor_schedules.py    # Shift overlap checks, break validation, holiday declarations
    ├── test_admin_appointments.py  # Admin pagination, filtering, masking, status state machine
    ├── test_admin_schedules.py     # Admin schedule oversight, hospital-wide holiday propagation
    └── test_rbac_security.py       # Patient isolation, doctor scope, receptionist/admin access
```

---

## 3. Concurrency & Booking Engine Strategy (Zero Double-Booking)

### Challenge in Distributed Environments (AKS)
When multiple pods of `appointment-service` process simultaneous booking requests for the same slot, a simple read-then-write approach creates a **Time-of-Check to Time-of-Use (TOCTOU)** race condition.

### Solution Architecture
1. **Transitional Shared-Database Mode (Phase 5):**
   - In SQLAlchemy 2.0, execute all booking and rescheduling operations inside an explicit `with db.begin():` transactional context.
   - Use `db.query(Appointment).with_for_update()` to lock existing appointments for that doctor on that date.
   - Acquire row locks on `DoctorProfile` (`with_for_update()`) to serialize concurrent bookings targeting the same doctor.
   - In multi-doctor operations (rescheduling to another doctor), acquire locks in ascending doctor ID order (`sorted([doc_a, doc_b])`) to guarantee deadlock prevention.
2. **Slot Exclusivity Verification:**
   - Inside the transaction, query:
     ```python
     overlap = db.query(Appointment).filter(
         Appointment.doctor_id == doctor_id,
         Appointment.appointment_date == appointment_date,
         Appointment.status.in_(["CONFIRMED", "PENDING"]),
         Appointment.start_time < end_time,
         Appointment.end_time > start_time
     ).with_for_update().first()
     if overlap:
         raise AppointmentConflictError("Selected slot is no longer available.")
     ```
   - If an overlap exists, rollback and return `HTTP 409 Conflict`.
   - If clear, execute `db.add(new_appointment)` and commit.

---

## 4. Step-by-Step Implementation Roadmap for Phase 5B

```mermaid
flowchart TD
    Step1["Step 1: Git Branching & Directory Scaffolding\nCreate feature/appointment-service, setup services/appointment-service/"]
    Step2["Step 2: Database Layer & Models\nSQLAlchemy 2.0 models, BigInteger PK cross-engine compatibility"]
    Step3["Step 3: Concurrency Engine & Slot Calculator\nReal-time slot engine, with_for_update row locking, conflict errors"]
    Step4["Step 4: Business Services & API Routers\nBookingService, ScheduleService, 5 FastAPI v1 routers, Pydantic schemas"]
    Step5["Step 5: Automated Test Suite Implementation\nWrite 40+ unit, integration, concurrency, and RBAC tests"]
    Step6["Step 6: Docker Containerization & Security\nNon-root Dockerfile, pinned dependencies, health probes"]
    Step7["Step 7: Verification & Acceptance Audit\nRun full pytest suite, verify MySQL 8.4 schema parity, submit report"]

    Step1 --> Step2 --> Step3 --> Step4 --> Step5 --> Step6 --> Step7
```

### Step 1: Git Branching & Directory Scaffolding
- Create branch: `git checkout -b feature/appointment-service`.
- Create folder structure `services/appointment-service/app/`, `tests/`.
- Create `requirements.txt` with pinned dependencies matching `identity-service` and `patient-provider-service`.
- Create `app/config.py` with environment variable loading.

### Step 2: Database Layer & Models
- Implement `app/database.py` with SQLAlchemy session management.
- Implement `PK_BIGINT` variant in `app/models/base.py` for seamless SQLite testing and MySQL production operation.
- Implement 5 authoritative models: `DoctorSchedule`, `DoctorBreak`, `DoctorHoliday`, `DoctorUnavailablePeriod`, `Appointment`.
- Implement read-only auxiliary models in `app/models/foreign_views.py` (`DoctorProfile`, `PatientProfile`, `Department`, `User`) to allow cross-table relationship navigation without owning write permissions.

### Step 3: Concurrency Engine & Slot Calculator
- Implement `slot_engine.py`:
  - Enforce rules: skip past dates/slots, exclude breaks, exclude declared holidays, exclude unavailable periods, exclude existing active bookings (`CONFIRMED`, `PENDING`).
  - Department eligibility: immediately suppress all slots if doctor's department is inactive (`doctor.department.is_active == False`).
- Implement `booking_service.py`:
  - Atomic booking with `with_for_update()`.
  - Deterministic doctor lock ordering in rescheduling.
  - Soft-cancellation (`status='CANCELLED'`) and immediate slot release.

### Step 4: Business Services & API Routers
- Implement routers matching all 24 specifications:
  - `api/v1/appointments.py`
  - `api/v1/availability.py`
  - `api/v1/schedules.py`
  - `api/v1/admin_appointments.py`
  - `api/v1/admin_schedules.py`
- Enforce clinical notes masking (`is_admin_operational`) for administrative listing and detail endpoints.
- Enforce administrative status state machine (rejection of `IN_PROGRESS` and `COMPLETED`).

### Step 5: Automated Test Suite Implementation
- Target: **At least 40 comprehensive automated tests** across:
  - Liveness and readiness health checks.
  - Slot generation exclusions (breaks, holidays, past times).
  - Concurrency double-booking prevention (`threading` / `asyncio` parallel booking race tests).
  - Rescheduling slot transfer and deadlock prevention.
  - Cancellation slot release verification.
  - Department booking eligibility enforcement.
  - Admin multi-criteria filtering, pagination, and clinical privacy masking.
  - RBAC negative authorization across all 4 roles.

### Step 6: Docker Containerization & Security
- Write production-grade `Dockerfile`:
  - Multi-stage build.
  - Non-root user execution (`UID 10001`).
  - No secrets or credentials baked into image.
  - Correct database connectivity via environment variables.
  - Built-in `HEALTHCHECK` pointing to `/health`.

### Step 7: Final Verification & Acceptance Audit
- Run full automated pytest suite.
- Verify 100% test pass rate.
- Document exact test run results in `APPOINTMENT_SERVICE_EXTRACTION_REPORT.md`.
- Present findings to user and await Phase 5B review.

---

## 5. Acceptance Criteria & Verification Checklist

Before Phase 5 can be considered complete, the extracted service must satisfy:

- [ ] Dedicated Git branch `feature/appointment-service` preserving all prior commit history.
- [ ] Monolith code (`MediConnect-main/`), `identity-service`, and `patient-provider-service` completely untouched.
- [ ] Database schema parity: all 5 owned tables match MySQL DDL and Django migrations 0002 & 0003 with zero drift.
- [ ] Concurrency protection verified: simulated simultaneous booking requests for identical slot produce exactly one 201 Created and one 409 Conflict.
- [ ] Slot generation verified: past slots, breaks, holidays, and active bookings properly excluded.
- [ ] Rescheduling verified: destination slot conflict detected; old slot released upon successful reschedule.
- [ ] Cancellation verified: slot immediately re-exposed in available slots upon cancellation.
- [ ] Inactive department guard verified: doctors in inactive departments cannot be booked or rescheduled.
- [ ] Clinical privacy verified: reasons for visit and clinical consultation notes masked for administrative users.
- [ ] Administrative state machine verified: `IN_PROGRESS` and `COMPLETED` rejected for administrative status updates.
- [ ] Standalone FastAPI microservice starts and passes health probes independently.
- [ ] 40+ automated tests passing with zero failures.

---

## 6. Stop Criteria & User Sign-Off

> [!IMPORTANT]
> **STOP RULE IN EFFECT:**
> In accordance with Phase 5A instructions, this comprehensive architecture audit concludes the audit phase.
> 
> **No implementation code or directories have been created in `services/appointment-service/`.**
> We now stop and await explicit user review and authorization before initiating Phase 5B extraction.

