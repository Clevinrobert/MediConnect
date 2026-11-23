# MediConnect — Phase 5A.1: Appointment Concurrency & Extraction Readiness Verification

**Document ID:** MEDICONNECT-ARCH-011  
**Revision:** 1.0 (Targeted Concurrency & Extraction Verification)  
**Phase:** Phase 5A.1 — Pre-Implementation Gate Verification  
**Status:** Verification Complete / Awaiting Implementation Authorization  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Summary & Verification Purpose

This verification report provides an exhaustive, read-only audit of the concurrency mechanisms, race condition defenses, transaction boundaries, and database protections governing the MediConnect appointment and scheduling subsystem.

### Audit Rule Compliance Checklist
- [x] **Read-only inspection:** Zero application code modified.
- [x] **No service modifications:** `MediConnect-main/`, `identity-service`, and `patient-provider-service` remain 100% untouched.
- [x] **No database modifications:** Live MySQL schema, tables, and data unaltered.
- [x] **No migration execution:** Zero migrations applied or generated.
- [x] **Git history preserved:** Active branch `feature/patient-provider-service`, commit `63b84e5` intact.
- [x] **Audit documents preserved:** All four Phase 5A documents in `docs/architecture/` remain intact and uncommitted.

---

## 2. Booking Concurrency Audit

### 2.1 Complete Entry Point Catalog

Every appointment creation, rescheduling, cancellation, and availability checking entry point across the monolithic codebase was inspected and mapped:

```mermaid
flowchart TD
    subgraph Clients["Entry Point Triggers"]
        P_UI["Patient Portal (Web)"]
        R_UI["Receptionist Portal (Web)"]
        A_UI["Admin Portal (Web)"]
        F_API["FastAPI REST Clients"]
    end

    subgraph Routers_Views["Controllers & Routers"]
        V_Book["patient_book_appointment_view\n(apps/core/views.py:1296)"]
        V_ManageP["patient_appointments_manage_view\n(apps/core/views.py:1386)"]
        V_ManageR["receptionist_appointments_manage_view\n(apps/core/views.py:1446)"]
        V_Admin["admin_appointments_view\n(apps/core/views.py:1483)"]
        R_Apt["appointments.py\n(fastapi_app/api/v1/appointments.py)"]
        R_Adm["admin_appointments.py\n(fastapi_app/api/v1/admin_appointments.py)"]
        R_Avail["availability.py\n(fastapi_app/api/v1/availability.py)"]
    end

    subgraph Service_Engine["Authoritative Core Engine (appointment_service.py)"]
        S_Book["AppointmentService.book_appointment()\n[Lines 25–175]"]
        S_Resched["AppointmentService.reschedule_appointment()\n[Lines 177–383]"]
        S_Cancel["AppointmentService.cancel_appointment()\n[Lines 385–458]"]
        S_Status["AppointmentService.admin_update_status()\n[Lines 725–818]"]
    end

    subgraph Sched_Engine["Availability Engine (scheduling_service.py)"]
        S_Slots["SchedulingService.generate_available_slots()\n[Lines 643–792]"]
    end

    P_UI --> V_Book
    P_UI --> V_ManageP
    R_UI --> V_Book
    R_UI --> V_ManageR
    A_UI --> V_Admin
    F_API --> R_Apt
    F_API --> R_Adm
    F_API --> R_Avail

    V_Book --> S_Book
    V_Book --> S_Slots
    V_ManageP --> S_Cancel
    V_ManageR --> S_Cancel
    V_ManageR --> S_Status
    V_Admin --> S_Resched
    V_Admin --> S_Cancel
    V_Admin --> S_Status
    R_Apt --> S_Book
    R_Apt --> S_Resched
    R_Apt --> S_Cancel
    R_Adm --> S_Resched
    R_Adm --> S_Cancel
    R_Adm --> S_Status
    R_Avail --> S_Slots
```

### 2.2 Entry Point Inventory Details

| Operation | Entry Point Name | File Location | Invoked Service Method | Concurrency / Locking Primitive |
| :--- | :--- | :--- | :--- | :--- |
| **Creation** | `POST /api/v1/appointments` | `fastapi_app/api/v1/appointments.py:37` | `AppointmentService.book_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Creation** | `patient_book_appointment_view` | `django_app/apps/core/views.py:1296` | `AppointmentService.book_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Rescheduling** | `PUT /api/v1/appointments/{id}/reschedule` | `fastapi_app/api/v1/appointments.py:133` | `AppointmentService.reschedule_appointment` | `transaction.atomic()`, ordered `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Rescheduling** | `POST /api/v1/admin/appointments/{id}/reschedule` | `fastapi_app/api/v1/admin_appointments.py:118` | `AppointmentService.reschedule_appointment` | `transaction.atomic()`, ordered `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Rescheduling** | `admin_appointments_view (action="reschedule")` | `django_app/apps/core/views.py:1533` | `AppointmentService.reschedule_appointment` | `transaction.atomic()`, ordered `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Cancellation** | `POST /api/v1/appointments/{id}/cancel` | `fastapi_app/api/v1/appointments.py:165` | `AppointmentService.cancel_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Cancellation** | `POST /api/v1/admin/appointments/{id}/cancel` | `fastapi_app/api/v1/admin_appointments.py:150` | `AppointmentService.cancel_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Cancellation** | `patient_appointments_manage_view (action="cancel")` | `django_app/apps/core/views.py:1386` | `AppointmentService.cancel_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Cancellation** | `receptionist_appointments_manage_view (action="cancel")` | `django_app/apps/core/views.py:1446` | `AppointmentService.cancel_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Cancellation** | `admin_appointments_view (action="cancel")` | `django_app/apps/core/views.py:1509` | `AppointmentService.cancel_appointment` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Cancellation** | `PATCH /api/v1/admin/appointments/{id}/status (new_status="CANCELLED")` | `fastapi_app/api/v1/admin_appointments.py:176` | `AppointmentService.admin_update_status` | `transaction.atomic()`, `DoctorProfile.select_for_update()`, `Appointment.select_for_update()` |
| **Availability** | `GET /api/v1/doctors/{id}/available-slots` | `fastapi_app/api/v1/availability.py:16` | `SchedulingService.generate_available_slots` | Non-locking read query (real-time slot calculation) |
| **Availability** | `patient_book_appointment_view (GET)` | `django_app/apps/core/views.py:1321` | `SchedulingService.generate_available_slots` | Non-locking read query (real-time slot calculation) |

---

### 2.3 Concurrency & Lock Evaluation for Booking (`book_appointment`)

Inspecting lines 25–175 of `MediConnect-main/backend/shared/services/appointment_service.py`:

1. **Transaction Boundary:**
   `with transaction.atomic():` opens at **line 63**. All subsequent locks, reads, conflict checks, and writes occur within this atomic transaction.
2. **Doctor Row Locking:**
   Lines 65–69:
   ```python
   doctor = (
       DoctorProfile.objects.select_for_update()
       .filter(id=doctor_id, is_active=True)
       .first()
   )
   ```
   - **Timing:** Lock is acquired **immediately** upon entering the transaction, before checking holidays, working shifts, breaks, or existing bookings.
   - **Scope:** Acquired strictly **inside** the atomic transaction.
   - **Impact:** Serializes all concurrent booking attempts for this specific doctor across threads and processes.
3. **Availability Recheck Inside Lock:**
   After row lock is held:
   - Line 74: Doctor's department is checked for active status.
   - Line 84: `DoctorHoliday` existence rechecked.
   - Line 89: `DoctorSchedule` matching rechecked.
   - Line 103: `DoctorBreak` overlap rechecked.
   - Line 120: `DoctorUnavailablePeriod` overlap rechecked.
   - Lines 130–140: **Existing booking overlap rechecked with row locking:**
     ```python
     existing_overlap = (
         Appointment.objects.select_for_update()
         .filter(
             doctor_id=doctor_id,
             appointment_date=appointment_date,
             status__in=["CONFIRMED", "PENDING"],
             start_time__lt=end_time,
             end_time__gt=start_time
         )
         .exists()
     )
     ```
   - Line 147: Patient conflicting active appointment rechecked.
4. **Insertion Point:**
   Lines 158–168:
   `appointment = Appointment.objects.create(...)` executes **before** the transaction exits.
5. **Exception & Rollback Handling:**
   - Any validation error (`ValueError`) or slot collision (`AppointmentConflictError`) raises an exception inside `with transaction.atomic():`.
   - The Python context manager catches the exception, issues a database `ROLLBACK`, releases all InnoDB row locks, and rolls back the transaction.
   - Post-commit notification hook (`transaction.on_commit(...)` at line 172) is dropped and never executed upon rollback.

---

## 3. Rescheduling Verification

Inspecting lines 177–383 of `MediConnect-main/backend/shared/services/appointment_service.py`:

### 3.1 Lock Ordering & Deadlock Prevention
- Lines 221–233:
  ```python
  old_doc_id = probe_apt.doctor_id
  target_doc_id = new_doctor_id if (new_doctor_id is not None) else old_doc_id
  doc_ids_to_lock = sorted(list(set([old_doc_id, target_doc_id])))
  locked_doctors = {}
  for doc_id in doc_ids_to_lock:
      doc = (
          DoctorProfile.objects.select_for_update()
          .filter(id=doc_id, is_active=True)
          .first()
      )
  ```
- **Confirmation:** When rescheduling from Doctor A to Doctor B, `sorted([old_doc_id, target_doc_id])` guarantees deterministic lock acquisition order. If Doctor 10 and Doctor 3 are involved, Doctor 3 is always locked first, then Doctor 10. Competing transfers in the opposite direction (Doctor 10 to Doctor 3) follow the exact same locking sequence, eliminating circular lock wait dependencies and preventing database deadlocks.

### 3.2 Old Slot Release
- Lines 328–334:
  `apt.appointment_date = new_date`, `apt.start_time = new_start_time`, `apt.end_time = new_end_time`, `apt.doctor = target_doctor`, and `apt.save()` update the existing appointment row in place.
- Upon transaction commit, the old slot (`old_date`, `old_start_time`, `old_doc_id`) is no longer occupied by any active record and is immediately bookable by other patients.

### 3.3 New Slot Validation
- Lines 259–326:
  Target doctor holiday, schedule shifts, breaks, unavailable periods, and competing bookings are re-validated before updating the record.
- Destination slot overlap check explicitly excludes the current appointment ID (`.exclude(id=apt.id)`) to prevent self-conflict when rescheduling start/end times with the same doctor.

### 3.4 Consistency on Failure
- Because all checks and updates reside within `with transaction.atomic():`, any exception (conflict, validation error, database disconnect) triggers an automatic rollback. The appointment retains its exact prior date, time, doctor, and status with zero data corruption.

---

## 4. Database-Enforced vs Application-Enforced Protections

Inspecting `database/mediconnect_schema.sql` (lines 190–280) and migrations `0002_...` and `0003_...`:

| Protection Target | Database Enforced? | Application Enforced? | Implementation Mechanism & Impact |
| :--- | :---: | :---: | :--- |
| **Referential Integrity (Patient/Doctor/User)** | **YES** | YES | MySQL `FOREIGN KEY` constraints (`ON DELETE RESTRICT` for patient/doctor, `ON DELETE SET NULL` for users). |
| **Consultation Integrity Protection** | **YES** | YES | `consultations.appointment_id` foreign key with `ON DELETE RESTRICT` physically blocks deleting appointments with clinical consultations. |
| **Single-Doctor Holiday Duplication** | **YES** | YES | `UNIQUE KEY uniq_doctor_holiday (doctor_id, holiday_date)` in `doctor_holidays`. |
| **Primary Key Uniqueness** | **YES** | YES | `BIGINT AUTO_INCREMENT PRIMARY KEY` on all 5 tables. |
| **Active Slot Double-Booking Prevention** | **NO** | **YES** | **CRITICAL:** MySQL schema has **NO unique constraint** on `(doctor_id, appointment_date, start_time)` in `appointments`. Uniqueness is enforced **100% at the application level** via `select_for_update()` row locking. |
| **Working Shift Overlap Prevention** | **NO** | **YES** | `doctor_schedules` has no unique constraint across shifts; overlap checked in `SchedulingService`. |
| **Break Overlap Prevention** | **NO** | **YES** | `doctor_breaks` has no unique constraint; overlap checked in `SchedulingService`. |
| **Unavailable Period Overlap** | **NO** | **YES** | `doctor_unavailable_periods` overlap checked in `SchedulingService`. |
| **Patient Concurrent Overlap** | **NO** | **YES** | Prevention of patient double-booking across doctors handled in `AppointmentService`. |
| **Inactive Department Booking Rejection** | **NO** | **YES** | Invariant enforced in `AppointmentService.book_appointment` and `reschedule_appointment`. |

> [!WARNING]
> ### Critical Architecture Finding: Absence of Database-Level Slot Uniqueness
> MySQL does not support partial unique indexes (e.g. `UNIQUE (doctor_id, appointment_date, start_time) WHERE status != 'CANCELLED'`). If a traditional unique constraint were placed on `(doctor_id, appointment_date, start_time)`, once an appointment is cancelled, that slot could **never be re-booked** by anyone because the cancelled record would occupy the unique key.
> 
> Consequently, **the database engine itself will permit duplicate overlapping rows if application-level locking is bypassed.** Concurrency control and double-booking prevention rely entirely on the application-level row-locking protocol.

---

## 5. Concurrency Test Suite Audit

Inspecting existing tests in `MediConnect-main/tests/backend/test_scheduling.py`:

| Test Scenario | Actually Tested in Monolith? | Test Location & Mechanism | Evaluation & Real Concurrency Assessment |
| :--- | :---: | :--- | :--- |
| **Two requests booking the same slot simultaneously** | **YES** | `test_scheduling.py:154` (`test_concurrency_double_booking_prevention`) | Uses `asyncio.gather` with two concurrent HTTP client requests targeting `POST /api/v1/appointments`. Verifies exactly one 201 Created and one 409 Conflict. |
| **Simultaneous Patient and Admin booking** | **YES** | `test_scheduling.py:154` | The two concurrent requests in `test_concurrency_double_booking_prevention` use a Patient token and an Admin token respectively. |
| **Simultaneous Reschedule vs New Booking** | **YES** | `test_scheduling.py:414` (`test_concurrent_reschedule_vs_new_booking`) | Uses `threading.Thread` and `threading.Barrier(2)` with separate MySQL connections. Verifies exactly one succeeds and one receives `AppointmentConflictError`. |
| **Simultaneous Two Reschedules into Same Slot** | **YES** | `test_scheduling.py:512` (`test_concurrent_two_reschedules_same_slot`) | Uses `threading.Thread` and `threading.Barrier(2)` simulating two distinct patients rescheduling into the same destination slot. Confirms lock serialization. |
| **Simultaneous Reschedule vs Cancellation** | **YES** | `test_scheduling.py:603` (`test_concurrent_reschedule_vs_cancellation`) | Uses `threading.Thread` and `threading.Barrier(2)` racing a reschedule against a cancellation on the same appointment. Confirms atomic state integrity. |
| **Two pure Patients booking same slot simultaneously** | **PARTIAL** | `test_scheduling.py:154` | Tested using Patient + Admin (on behalf of Patient), but not two pure `PATIENT` role bearer tokens booking distinct patient profiles simultaneously. |
| **Two requests booking overlapping, staggered slots** | **NO** | Sequential overlap tests exist, but **not concurrent race tests** | Staggered overlaps (e.g. 10:00–10:30 vs 10:15–10:45) are tested sequentially, but not under simultaneous multi-threaded execution. |
| **Simultaneous Receptionist and Patient booking** | **NO** | Not explicitly tested | Receptionist payload format (`patient_id` parameter) not raced against a direct patient booking. |
| **Transaction rollback state verification** | **PARTIAL** | Verified implicitly via clean 409 handling | No dedicated test simulating a mid-transaction database disconnect or forced exception to inspect dirty row absence. |

> [!NOTE]
> Concurrency protection in the monolith **is genuinely tested under actual concurrent execution** via `asyncio.gather` and multi-threaded `threading.Barrier` synchronization with distinct database connections. However, coverage gaps exist for staggered overlapping intervals and pure multi-patient token concurrency.

---

## 6. Microservice Extraction Readiness & Multi-Instance AKS Scaling

Can the proposed standalone FastAPI Appointment Service use MySQL row-level locking across multiple AKS instances?

### 6.1 Feasibility Confirmation
**YES.** In the transitional shared-database architecture:
- All AKS pods connect to the centralized **Azure Database for MySQL Flexible Server**.
- MySQL InnoDB row-level locks (`SELECT ... FOR UPDATE`) are held by database connection threads inside the MySQL engine.
- Regardless of whether Request 1 arrives at Pod A and Request 2 arrives at Pod B, when Pod A issues `SELECT ... FOR UPDATE`, the MySQL server blocks Pod B until Pod A commits or rolls back.

### 6.2 Target SQLAlchemy 2.0 Concurrency Implementation
```python
# app/services/booking_service.py
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session
from app.models.schedule import DoctorSchedule, DoctorBreak, DoctorHoliday, DoctorUnavailablePeriod
from app.models.appointment import Appointment
from app.models.foreign_views import DoctorProfile, PatientProfile

def book_appointment(db: Session, patient_id: int, doctor_id: int, appointment_date: date,
                     start_time: time, end_time: time, appointment_type: str, reason: str, user_id: int):
    # 1. Open transaction boundary
    with db.begin():
        # 2. Acquire exclusive row lock on DoctorProfile (Level 1 Lock)
        doctor = db.execute(
            select(DoctorProfile)
            .where(DoctorProfile.id == doctor_id, DoctorProfile.is_active == True)
            .with_for_update()
        ).scalar_one_or_none()
        if not doctor:
            raise ValueError("Doctor not found or inactive.")

        if doctor.department and not doctor.department.is_active:
            raise ValueError("Doctor's department is inactive.")

        # 3. Check holiday, schedule, break, unavailable period (in-transaction)
        # ... validation checks ...

        # 4. Check competing active appointment with row lock (Level 2 Lock)
        existing_overlap = db.execute(
            select(Appointment)
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_date == appointment_date,
                Appointment.status.in_(["CONFIRMED", "PENDING"]),
                Appointment.start_time < end_time,
                Appointment.end_time > start_time
            )
            .with_for_update()
        ).scalars().first()

        if existing_overlap:
            raise AppointmentConflictError("This slot has already been booked.")

        # 5. Insert new appointment
        new_apt = Appointment(
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_date=appointment_date,
            start_time=start_time,
            end_time=end_time,
            appointment_type=appointment_type,
            status="CONFIRMED",
            reason_for_visit=reason,
            created_by_id=user_id
        )
        db.add(new_apt)
        # Commit occurs automatically upon exiting with db.begin()
```

### 6.3 Concurrency Architecture Invariants for Extraction
1. **Connection Lifecycle:** FastAPI dependency injection `Depends(get_db)` provides an isolated `Session` per HTTP request, bound to a pooled PyMySQL connection.
2. **Lock Hierarchy & Deadlock Prevention:**
   - Always acquire `DoctorProfile` lock first, followed by `Appointment` lock.
   - For multi-doctor rescheduling, always sort doctor IDs: `for doc_id in sorted([old_id, new_id]): ... with_for_update()`.
3. **Deadlock Retry Middleware:** Under high AKS concurrency, MySQL error `1213: Deadlock found` can occur. A lightweight retry decorator on service booking methods will execute up to 3 retries with 50ms exponential jitter.
4. **Decoupled Database Risk (Phase 8 Warning):** When `patient-provider-service` and `appointment-service` are fully migrated to separate databases in future Phase 8, `appointment-service` will no longer be able to execute `with_for_update()` on `doctor_profiles`. At that stage, a **MySQL Named Advisory Lock** (`SELECT GET_LOCK(concat('apt_lock_', doctor_id, '_', date), 10)`) or an in-service slot allocation table must replace the cross-table row lock.

---

## 7. Git & Preservation Verification

Inspection of the repository state confirms:

```text
Branch: feature/patient-provider-service
Head Commit: 63b84e5 test(security): add regression test for dual RECEPTIONIST and DOCTOR role access

Untracked Planning Documents in docs/architecture/:
  - docs/architecture/APPOINTMENT_SERVICE_AUDIT.md
  - docs/architecture/APPOINTMENT_SERVICE_DATABASE_MAPPING.md
  - docs/architecture/APPOINTMENT_SERVICE_API_MAPPING.md
  - docs/architecture/APPOINTMENT_SERVICE_EXTRACTION_PLAN.md

Working Tree:
  - MediConnect-main/: 0 modified files, 0 deleted files
  - services/identity-service/: 0 modified files
  - services/patient-provider-service/: 0 modified files
  - services/appointment-service/: Not yet created
  - Database schema & migrations: 0 changes
```

---

## 8. Final Audit Conclusion

Based on this targeted verification of booking concurrency, lock ordering, database constraints, test coverage, and multi-instance FastAPI extraction feasibility, the Appointment Service audit is concluded as:

### **READY WITH DOCUMENTED RISKS**

### Summary of Documented Risks & Mitigations
1. **Risk 1 (Database Constraint Absence):** MySQL schema has no partial unique constraint on active appointment slots. Double-booking prevention relies 100% on application-level row locking.  
   *Mitigation:* The extracted FastAPI service must strictly encapsulate all booking and rescheduling writes inside transactional `with_for_update()` blocks; direct SQL writes are prohibited.
2. **Risk 2 (Cross-Service Row Locking in Shared DB):** Locking `DoctorProfile` row inside `appointment-service` spans logical service boundaries.  
   *Mitigation:* Approved for Phase 5 transitional shared database; documented for transition to MySQL Named Advisory Locks (`GET_LOCK`) in Phase 8.
3. **Risk 3 (Test Coverage Gaps):** Existing monolith test suite lacks pure patient-to-patient simultaneous booking races and staggered overlapping intervals.  
   *Mitigation:* The Phase 5B microservice test suite will implement these exact test cases to ensure comprehensive concurrency verification.

---

**STOP RULE IN EFFECT:** Verification complete. Awaiting user authorization to create branch `feature/appointment-service` and begin Phase 5B implementation.

