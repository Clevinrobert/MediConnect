# MediConnect — Appointment Service Architecture & Extraction Audit

**Document ID:** MEDICONNECT-ARCH-007  
**Revision:** 1.0 (Phase 5A Comprehensive Architecture Audit)  
**Phase:** Phase 5A — Appointment Service Architecture Audit  
**Status:** Audit Complete / Awaiting User Approval for Phase 5B Extraction  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Summary & Audit Scope

This audit establishes the definitive baseline for extracting the **Appointment Service** (`services/appointment-service`) from the monolithic MediConnect application into an independent, production-ready FastAPI microservice for Microsoft Azure Kubernetes Service (AKS).

### Strict Extraction Constraints & Invariants
1. **Audit-Only Phase:** No application code, Docker configurations, or microservice source files are created or modified during Phase 5A.
2. **Monolith Integrity:** The original monolith source tree (`MediConnect-main/`), `identity-service`, and `patient-provider-service` remain strictly untouched.
3. **Database Immutability:** Existing MySQL schemas, Django migration histories, and live database data are preserved without modification.
4. **Zero Double-Booking Guarantee:** The extracted service must strictly replicate and maintain the atomic concurrency control, row-level locking, and TOCTOU (Time-of-Check to Time-of-Use) race condition prevention present in the monolithic service.
5. **Transitional Shared-Database Architecture:** The service operates against the existing `mediconnect` MySQL 8.4 database, maintaining exclusive logical ownership of its designated tables while accessing cross-service entities (`doctor_profiles`, `patient_profiles`, `users`) via clean architectural boundaries.

---

## 2. Codebase Inventory & Component Catalog

The monolithic scheduling and appointment subsystem comprises database schemas, Django models, service layers, FastAPI API routers, Django views/templates, and automated test suites.

```mermaid
flowchart TD
    subgraph Monolith_Appointment_Subsystem["Monolith Appointment Subsystem"]
        DDL["MySQL DDL (mediconnect_schema.sql)\n5 Owned Tables"]
        Migrations["Django Migrations\n(0002_appointment_..., 0003_alter_...)"]
        Models["Django ORM Models (apps/core/models.py)\nDoctorSchedule, DoctorBreak, DoctorHoliday,\nDoctorUnavailablePeriod, Appointment"]
        Services["Service Layer (backend/shared/services/)\nAppointmentService (884 lines)\nSchedulingService (792 lines)"]
        FastAPI_APIs["FastAPI Routers (fastapi_app/api/v1/)\nappointments.py (185 lines)\nadmin_appointments.py (199 lines)\nschedules.py (186 lines)\nadmin_schedules.py (323 lines)\navailability.py (30 lines)"]
        Django_Views["Django Views & Portals (apps/core/views.py)\npatient_appointments_view\npatient_book_appointment_view\nreceptionist_appointments_view\nadmin_appointments_view\ndoctor_schedule_view\nadmin_schedules_view"]
        Tests["Automated Test Suites (tests/backend/)\ntest_scheduling.py (738 lines)\ntest_admin_appointments.py (341 lines)\ntest_admin_schedules.py (643 lines)\ntest_department_booking_eligibility.py (339 lines)"]
    end

    DDL --> Migrations --> Models --> Services
    Services --> FastAPI_APIs
    Services --> Django_Views
    FastAPI_APIs -.-> Tests
    Services -.-> Tests
```

### Detailed Component Inventory Table

| Component Category | File Path / Location | Lines / Size | Primary Responsibilities |
| :--- | :--- | :--- | :--- |
| **Authoritative DDL** | `database/mediconnect_schema.sql` (Lines 190–280) | 90 lines | Table definitions for `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`, `appointments`. |
| **Django Migrations** | `django_app/apps/core/migrations/0002_appointment_...` | 125 lines | Initial creation of 5 scheduling tables with foreign keys and composite indexes. |
| **Django Migrations** | `django_app/apps/core/migrations/0003_alter_appointment_...` | 24 lines | Enforces `ON DELETE PROTECT` for `Appointment.doctor` and `Appointment.patient`. |
| **Django ORM Models** | `django_app/apps/core/models.py` (Lines 256–478) | 223 lines | ORM definitions: `DoctorSchedule`, `DoctorBreak`, `DoctorHoliday`, `DoctorUnavailablePeriod`, `Appointment`. |
| **Core Service Layer** | `shared/services/appointment_service.py` | 884 lines | Atomic booking engine, row locking, rescheduling, cancellation, list filtering, admin KPIs, status transitions. |
| **Scheduling Service** | `shared/services/scheduling_service.py` | 792 lines | Working schedule CRUD, break coordination, single/hospital holidays, unavailabilities, slot generation engine. |
| **FastAPI: Appointments** | `fastapi_app/api/v1/appointments.py` | 185 lines | Patient/Receptionist booking (`POST /appointments`), list (`GET`), detail (`GET /{id}`), reschedule (`PUT`), cancel (`POST`). |
| **FastAPI: Admin Appointments** | `fastapi_app/api/v1/admin_appointments.py` | 199 lines | Admin KPI (`GET /kpi`), paginated search (`GET`), detail (`GET /{id}`), reschedule (`POST`), cancel (`POST`), status patch (`PATCH`). |
| **FastAPI: Doctor Schedules** | `fastapi_app/api/v1/schedules.py` | 186 lines | Authenticated doctor schedule (`/doctors/me/schedules`), breaks (`/breaks`), holidays (`/holidays`), unavailable periods (`/unavailable-periods`). |
| **FastAPI: Admin Schedules** | `fastapi_app/api/v1/admin_schedules.py` | 323 lines | Admin KPI (`GET /kpi`), schedule shifts CRUD & toggle, break CRUD & toggle, hospital-wide holidays, unavailabilities. |
| **FastAPI: Slot Generation** | `fastapi_app/api/v1/availability.py` | 30 lines | Public availability query (`GET /doctors/{doctor_id}/available-slots?date=YYYY-MM-DD`). |
| **FastAPI Schemas** | `fastapi_app/schemas/scheduling.py` | 239 lines | Pydantic contracts for schedules, breaks, holidays, unavailable periods, slots, appointments, admin overrides. |
| **FastAPI Schemas** | `fastapi_app/schemas/admin_appointments.py` | 104 lines | Pydantic contracts for admin pagination, audit history, KPI metrics, rescheduling, cancellation, and status patch. |
| **Django Core Views** | `django_app/apps/core/views.py` (Lines 900–1550) | ~650 lines | Portal workflows: patient booking/management, doctor schedule editor, receptionist appointments, admin oversight hub. |
| **Automated Tests** | `tests/backend/test_scheduling.py` | 738 lines | Concurrency race tests, slot exclusion tests, booking lifecycle, RBAC negative authorization. |
| **Automated Tests** | `tests/backend/test_admin_appointments.py` | 341 lines | Admin search/pagination, clinical masking, status state machine, admin reschedule/cancellation, live KPI aggregation. |
| **Automated Tests** | `tests/backend/test_admin_schedules.py` | 643 lines | Schedule validation, break boundaries, hospital closure propagation, slot suppression, non-destructive schedule delete. |
| **Automated Tests** | `tests/backend/test_department_booking_eligibility.py` | 339 lines | Booking rejection when doctor department is inactive, slot suppression, historical appointment preservation. |

---

## 3. Appointment Lifecycle Traceability

The MediConnect appointment lifecycle progresses through strict, validated states from initial availability discovery to post-consultation completion or cancellation.

```mermaid
stateDiagram-v2
    [*] --> AvailableSlot: Doctor publishes schedule & availability
    AvailableSlot --> PENDING: Booked by Patient / Receptionist (when approval required)
    AvailableSlot --> CONFIRMED: Booked atomically via book_appointment()
    PENDING --> CONFIRMED: Admin / Receptionist confirms appointment
    PENDING --> CANCELLED: Patient / Receptionist / Admin cancels
    CONFIRMED --> CONFIRMED: Rescheduled to new date/time (Destination slot locked)
    CONFIRMED --> CANCELLED: Patient / Receptionist / Admin cancels (Slot released)
    CONFIRMED --> NO_SHOW: Attending date passed without attendance (Admin action)
    CONFIRMED --> IN_PROGRESS: Attending Doctor initiates Clinical Consultation
    IN_PROGRESS --> COMPLETED: Attending Doctor completes Consultation & Prescriptions
    CANCELLED --> [*]
    NO_SHOW --> [*]
    COMPLETED --> [*]
```

### Complete Lifecycle Step-by-Step Walkthrough

#### 1. Availability Probing & Discovery
- A patient, doctor, or receptionist requests available slots via `GET /api/v1/doctors/{doctor_id}/available-slots?date=YYYY-MM-DD`.
- `SchedulingService.generate_available_slots(doctor_id, target_date)` validates:
  - Date is not in the past (`target_date >= today`).
  - Doctor is active (`doctor.is_active == True`).
  - Attending doctor's department is active (`doctor.department.is_active == True`).
  - Doctor is not on holiday on `target_date`.
  - Doctor has active weekly schedule shifts covering the target weekday.
  - Slots do not overlap with scheduled breaks, declared unavailable periods, or existing active (`CONFIRMED`, `PENDING`) appointments.

#### 2. Atomic Booking (`POST /api/v1/appointments`)
- Executed inside a transactional boundary (`transaction.atomic()`):
  1. Validates `start_time < end_time` and `appointment_date >= today`.
  2. Acquires row lock on `DoctorProfile` (`select_for_update()`) to serialize concurrent bookings for that doctor.
  3. Verifies doctor and department activity.
  4. Re-validates holiday, working schedule shift, breaks, and unavailable period overlap inside the locked block.
  5. **Double-Booking Check:** Queries `Appointment.objects.select_for_update()` for any existing appointment for this doctor on this date with `status in ['CONFIRMED', 'PENDING']` where `start_time < end_time AND end_time > start_time`.
  6. **Patient Conflict Check:** Verifies the patient has no other active booking overlapping this window across any doctor.
  7. Inserts new record into `appointments` with `status='CONFIRMED'`.
  8. Registers post-commit notification trigger (`NotificationService.notify_appointment_booked`).

#### 3. Rescheduling (`PUT /api/v1/appointments/{id}/reschedule` & `POST /admin/appointments/{id}/reschedule`)
- Executed inside a transactional boundary with deterministic, multi-table row locking:
  1. Validates authorization: Patient owns appointment, Doctor is assigned, or User is Receptionist/Admin.
  2. Validates appointment is not `CANCELLED` or `COMPLETED`.
  3. **Deterministic Multi-Doctor Lock Acquisition:** If the appointment is being reassigned to a new doctor, doctor profile locks are acquired in ascending primary-key order (`sorted([old_doc_id, target_doc_id])`) to prevent database deadlocks.
  4. Acquires row lock on the `Appointment` record (`select_for_update()`).
  5. Re-validates target doctor holiday, working shifts, breaks, and unavailable periods.
  6. **Destination Slot Double-Booking Check:** Verifies no competing active booking exists for target doctor at new time, excluding the current appointment being rescheduled (`.exclude(id=apt.id)`).
  7. Checks patient conflict for new window (excluding current appointment).
  8. Updates `appointment_date`, `start_time`, `end_time`, `doctor_id` (if changed), sets `status='CONFIRMED'`.
  9. Appends clinical audit event (`APPOINTMENT_RESCHEDULE`).
  10. Triggers post-commit notification (`NotificationService.notify_appointment_rescheduled`).

#### 4. Cancellation (`POST /api/v1/appointments/{id}/cancel` & `POST /admin/appointments/{id}/cancel`)
- Executed inside an atomic transaction:
  1. Validates requesting user ownership/RBAC.
  2. Acquires `DoctorProfile` row lock followed by `Appointment` row lock.
  3. Verifies status: cannot cancel if already `CANCELLED` or `COMPLETED`.
  4. Updates `status='CANCELLED'`, records mandatory `cancellation_reason`, `cancelled_by_id`, and `cancelled_at=timezone.now()`.
  5. **Immediate Slot Release:** Because slot generation and conflict queries only filter `status in ['CONFIRMED', 'PENDING']`, transitioning to `CANCELLED` immediately releases the slot for other patients to book.
  6. Appends clinical audit log (`APPOINTMENT_CANCEL`).
  7. Triggers post-commit notification (`NotificationService.notify_appointment_cancelled`).

#### 5. Administrative Status State Machine (`PATCH /api/v1/admin/appointments/{id}/status`)
- Administrators can manage appointment attendance without interfering with clinical sovereignty:
  - `PENDING -> CONFIRMED`: Permitted for front-desk / administrator verification.
  - `CONFIRMED -> NO_SHOW`: Permitted only if the scheduled date has arrived/passed (`appointment_date <= today`). Cannot mark future appointments as `NO_SHOW`.
  - `CONFIRMED / PENDING -> CANCELLED`: Permitted with mandatory administrative reason.
  - `* -> IN_PROGRESS` or `* -> COMPLETED`: **Strictly Forbidden for Administrators.** Only attending clinicians operating through Clinical Service can initiate or complete consultations.

---

## 4. Doctor Scheduling & Availability Architecture

Doctor availability is governed by four distinct, cascading tiers of scheduling models:

```mermaid
flowchart TD
    Tier1["Tier 1: Weekly Working Schedules (doctor_schedules)\nDefines recurring weekly shifts (e.g., Mon 09:00-17:00, 30m slots)"]
    Tier2["Tier 2: Recurring / Daily Breaks (doctor_breaks)\nCarves out recurring breaks (e.g., Daily Lunch 12:30-13:30)"]
    Tier3["Tier 3: Calendar Holidays (doctor_holidays)\nSuppresses entire calendar dates (Individual doctor or Hospital-wide)"]
    Tier4["Tier 4: Dynamic Unavailable Periods (doctor_unavailable_periods)\nBlocks arbitrary datetime ranges (e.g., Surgery, Conference)"]
    
    Tier1 --> BaseSlots["Raw Shift Intervals"]
    BaseSlots --> ExcludeBreaks{"Overlap Break?"}
    ExcludeBreaks -- Yes --> DiscardSlot1["Discard Slot"]
    ExcludeBreaks -- No --> ExcludeHolidays{"On Holiday?"}
    ExcludeHolidays -- Yes --> DiscardSlot2["Discard All Slots for Day"]
    ExcludeHolidays -- No --> ExcludeUnavail{"Overlap Unavailability?"}
    ExcludeUnavail -- Yes --> DiscardSlot3["Discard Slot"]
    ExcludeUnavail -- No --> ExcludeBookings{"Overlap Active Booking?"}
    ExcludeBookings -- Yes --> DiscardSlot4["Discard Slot"]
    ExcludeBookings -- No --> AvailableSlot["Expose Bookable Slot"]
```

### 1. Working Schedules (`doctor_schedules`)
- Defines weekly recurring shifts for a doctor.
- Key fields: `doctor_id`, `weekday` (0=Monday ... 6=Sunday), `start_time`, `end_time`, `slot_duration_minutes` (5–240, default 30), `effective_from`, `effective_until`, `is_active`.
- Validation: Overlapping shifts for the same doctor on the same weekday with overlapping effective date ranges are strictly rejected.
- Concurrency: `SchedulingService.create_or_update_schedule` locks the parent `DoctorProfile` row to serialize concurrent shift updates.

### 2. Scheduled Breaks (`doctor_breaks`)
- Carves out non-bookable windows within working shifts (e.g., Lunch 12:30–13:30).
- Fields: `doctor_id`, `weekday` (Nullable; `NULL` applies to all active working days), `start_time`, `end_time`, `description`, `is_active`.
- Validation: Break must fall completely within the doctor's active scheduled working hours for the corresponding weekday. Cannot overlap another break for that doctor.

### 3. Declared Holidays (`doctor_holidays`)
- Completely removes a specific date from a doctor's booking calendar.
- Fields: `doctor_id`, `holiday_date`, `description`.
- Composite Unique Constraint: `UNIQUE KEY uniq_doctor_holiday (doctor_id, holiday_date)`.
- Hospital-Wide Closure Mode: `SchedulingService.create_hospital_holiday` supports atomic batch creation across all active doctors (`DoctorProfile.objects.filter(is_active=True)`) inside a single database transaction.

### 4. Unavailable Periods (`doctor_unavailable_periods`)
- Blocks specific ad-hoc datetime intervals (e.g., Emergency call, Grand Rounds, Medical Conference).
- Fields: `doctor_id`, `start_datetime`, `end_datetime`, `reason`, `created_by_id`.
- Validation: `start_datetime < end_datetime`. Overlapping unavailable periods for the same doctor are rejected.

---

## 5. Dynamic Slot Generation Algorithm

The slot calculation algorithm (`SchedulingService.generate_available_slots`) runs in real-time without caching stale availability.

### Detailed Execution Trace
```
Function: generate_available_slots(doctor_id: int, target_date: date) -> List[Slot]:
  1. If target_date < today: RETURN [] (Never expose past dates)
  2. Query DoctorProfile by doctor_id. If not found or is_active is False: RETURN []
  3. If doctor.department is not None and doctor.department.is_active is False: RETURN []
  4. Query DoctorHoliday where doctor_id = doctor_id AND holiday_date = target_date
     If exists: RETURN [] (Entire day suppressed)
  5. weekday = target_date.weekday()
  6. Query DoctorSchedule where doctor_id = doctor_id AND weekday = weekday AND is_active = True
     Filter by effective_from <= target_date AND effective_until >= target_date
     If empty: RETURN []
  7. Query DoctorBreak where doctor_id = doctor_id AND is_active = True AND (weekday = weekday OR weekday IS NULL)
     Filter by effective dates
  8. Query DoctorUnavailablePeriod where doctor_id = doctor_id
     AND start_datetime < target_date 23:59:59.999999 AND end_datetime > target_date 00:00:00
  9. Query Appointment where doctor_id = doctor_id AND appointment_date = target_date
     AND status IN ('CONFIRMED', 'PENDING')
 10. For each schedule shift in valid_schedules:
       slot_duration = timedelta(minutes=sched.slot_duration_minutes)
       current_start = combine(target_date, sched.start_time)
       sched_end = combine(target_date, sched.end_time)
       While current_start + slot_duration <= sched_end:
         slot_end = current_start + slot_duration
         Rule A: If target_date == today AND current_start.time() <= now.time(): SKIP
         Rule B: If slot overlaps with any break in breaks: SKIP
         Rule C: If slot overlaps with any unavailable period: SKIP
         Rule D: If slot overlaps with any appointment in active_appointments: SKIP
         Add slot {doctor_id, date, start_time, end_time, slot_duration_minutes, is_telehealth_available}
         current_start += slot_duration
 11. RETURN available_slots
```

---

## 6. Concurrency Control, Race Conditions & Double-Booking Prevention

Preventing double-booking in a clinical management platform is a mission-critical safety requirement. Two concurrent patients clicking "Book" simultaneously for the same doctor, date, and 10:00–10:30 slot must never result in two confirmed bookings.

### Monolith Concurrency Mechanism
The monolith enforces concurrency using MySQL InnoDB row-level locking via Django ORM `select_for_update()` inside `transaction.atomic()`:
```python
with transaction.atomic():
    # 1. Acquire exclusive write lock on parent DoctorProfile row
    doctor = DoctorProfile.objects.select_for_update().filter(id=doctor_id, is_active=True).first()
    
    # 2. Check for overlapping active appointments with exclusive row lock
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
    if existing_overlap:
        raise AppointmentConflictError("Slot already booked")
        
    # 3. Insert new appointment
    Appointment.objects.create(...)
```

### Analysis of the Concurrency Lock Hierarchy
The monolith establishes a strict two-level lock hierarchy:
1. **Level 1 (Parent Anchor):** `DoctorProfile` row lock (`select_for_update()`). In multi-doctor operations (rescheduling to another doctor), doctor IDs are sorted in ascending order (`sorted([doc_a, doc_b])`) before locking to prevent cyclic deadlocks.
2. **Level 2 (Entity Lock):** `Appointment` row lock (`select_for_update()`).

### Multi-Instance AKS Scaling Considerations
When running multiple pods of `appointment-service` in Kubernetes:
1. **Transitional Shared-Database Architecture (Phase 5):**
   - All AKS pods connect to the central Azure Database for MySQL Flexible Server.
   - InnoDB row-level locking on MySQL (`SELECT ... FOR UPDATE`) operates across database connection threads. Regardless of which pod issues the transaction, MySQL InnoDB serializes the locks on the database server.
   - **Conclusion:** Database-level row locking remains fully effective across horizontally scaled microservice pods in Phase 5.
2. **Decoupled Cross-Service Boundary (Future Phase 8):**
   - In a fully partitioned database where `doctor_profiles` resides in a distinct database from `appointments`, `appointment-service` cannot issue `SELECT ... FOR UPDATE` against `doctor_profiles`.
   - **Recommended Future Proofing:**
     - Implement **MySQL Named Advisory Locks** (`SELECT GET_LOCK('appointment_doc_{doctor_id}_{date}', 10)`).
     - Alternatively, use a **Dedicated Slot Allocation / Reservation Table** or a conditional booking constraint in `appointments`.
     - For Phase 5B extraction, since the shared database is preserved, using transactional row locks on the appointment table combined with slot locking guarantees zero double-booking.

---

## 7. Role-Based Access Control (RBAC) & Privacy Invariants

The Appointment Service enforces strict role segregation across four distinct user personas:

| Capability / Endpoint | PATIENT | DOCTOR | RECEPTIONIST | ADMIN |
| :--- | :---: | :---: | :---: | :---: |
| **View Available Slots** (`GET /available-slots`) | Allowed | Allowed | Allowed | Allowed |
| **Book Appointment (Self)** (`POST /appointments`) | Allowed (Own ID only) | Denied | Allowed (For Patient) | Allowed (For Patient) |
| **Book Appointment (On Behalf)** | Denied | Denied | Allowed (`patient_id` req.) | Allowed (`patient_id` req.) |
| **View Appointment Detail** (`GET /appointments/{id}`) | Allowed (Own only) | Allowed (Assigned only) | Allowed (All) | Allowed (All - Masked) |
| **List Appointments** (`GET /appointments`) | Scoped to self | Scoped to assigned | Scoped to date/doc | All (Masked) |
| **Reschedule Appointment** (`PUT .../reschedule`) | Allowed (Own only) | Denied | Allowed | Allowed |
| **Cancel Appointment** (`POST .../cancel`) | Allowed (Own only) | Denied | Allowed | Allowed |
| **Manage Doctor Schedule** (`/doctors/me/schedules`) | Denied | Allowed (Own only) | Denied | Denied (Use Admin API) |
| **Admin Master Schedule Oversight** (`/admin/schedules`) | Denied | Denied | Denied | Allowed |
| **Admin Master Appointment Oversight** (`/admin/appointments`)| Denied | Denied | Denied | Allowed |
| **Status Patch: CONFIRMED** (`PATCH .../status`) | Denied | Denied | Allowed (via View) | Allowed |
| **Status Patch: NO_SHOW** (`PATCH .../status`) | Denied | Denied | Denied | Allowed (Past dates) |
| **Status Patch: IN_PROGRESS / COMPLETED** | Denied | Allowed (Clinical Svc) | Denied | **Strictly Forbidden** |

### Clinical Privacy Invariants
1. **Clinical Notes Masking:** The `reason_for_visit` and clinical consultation details (`diagnosis`, `examination_notes`, `treatment_plan`) are strictly excluded or masked from administrative responses (`is_admin_operational=True`).
2. **Audit Logging:** Administrative status changes, cancellations, and reschedules append immutable audit records via `ClinicalAuditService`.
3. **Audit Redaction:** Diagnostic and clinical text fields are stripped and replaced with `[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]` before reaching audit indices.

---

## 8. Inter-Service & Cross-Domain Dependencies

```mermaid
flowchart LR
    IdentitySvc["Identity Service\n(Port 8001)\nAuth, Tokens, User IDs"]
    PatientProviderSvc["Patient & Provider Service\n(Port 8002)\nDoctor & Patient Profiles, Depts"]
    AppointmentSvc["Appointment Service\n(Port 8003)\nSchedules, Slots, Bookings"]
    ClinicalSvc["Clinical Service\n(Port 8004)\nConsultations, Prescriptions"]
    Notifications["Notification Module\n(Background Engine)\nUser Alerts & SMS/Email"]

    IdentitySvc -->|Bearer Token & User Claims| AppointmentSvc
    AppointmentSvc -->|Verify Doctor/Patient & Dept Status| PatientProviderSvc
    ClinicalSvc -->|References appointment_id (FK)| AppointmentSvc
    AppointmentSvc -->|Post-Commit Events| Notifications
```

### Specific Cross-Service Touchpoints
1. **Identity Service:**
   - Provides JWT bearer tokens and claims (`user_id`, `username`, `roles`).
   - Foreign key references in `appointments`: `created_by_id`, `cancelled_by_id` target `users.id`.
   - Foreign key reference in `doctor_unavailable_periods`: `created_by_id` targets `users.id`.
2. **Patient & Provider Service:**
   - Foreign key references in `appointments`: `doctor_id` targets `doctor_profiles.id`, `patient_id` targets `patient_profiles.id`.
   - Foreign key references in `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`: all target `doctor_profiles.id`.
   - Business rule check: Attending doctor's department must be active (`doctor.department.is_active == True`).
   - Business rule check: Doctor must be active (`doctor.is_active == True`).
3. **Clinical Service:**
   - Downstream dependency: `consultations.appointment_id` has a unique foreign key referencing `appointments.id` with `ON DELETE RESTRICT`.
   - Invariant: An appointment cannot be deleted or rescheduled once a consultation has reached `IN_PROGRESS` or `COMPLETED`.
4. **Notifications Module:**
   - High-level event hooks invoked inside `transaction.on_commit()`:
     - `NotificationService.notify_appointment_booked(appointment_id)`
     - `NotificationService.notify_appointment_confirmed(appointment_id)`
     - `NotificationService.notify_appointment_rescheduled(appointment_id, new_date, new_time, deduplication_key)`
     - `NotificationService.notify_appointment_cancelled(appointment_id, reason)`

---

## 9. Automated Test Coverage & Gap Analysis

### Existing Test Assets in Monolith
- **`tests/backend/test_scheduling.py` (738 lines):**
  - Slot generation working hours & lunch break exclusions.
  - Holiday and unavailable period exclusions.
  - Appointment booking and cancellation lifecycle (slot release verified).
  - Concurrency double-booking prevention (`asyncio.gather` testing simultaneous requests for identical slot).
  - Patient negative authorization (cannot alter doctor schedules, cannot access other patient's appointment).
  - Rescheduling lifecycle and slot re-allocation.
- **`tests/backend/test_admin_appointments.py` (341 lines):**
  - Admin appointment listing pagination, multi-criteria filtering.
  - Clinical notes masking for administrators.
  - Admin status transitions (`PENDING -> CONFIRMED`, `CONFIRMED -> NO_SHOW`, rejection of `IN_PROGRESS`).
  - Admin rescheduling with conflict detection.
  - Admin cancellation with mandatory reason.
  - Real-time operational KPI aggregation.
- **`tests/backend/test_admin_schedules.py` (643 lines):**
  - Working schedule shift CRUD, overlap detection, effective dates.
  - Break creation, daily vs weekday scoping, working hours containment.
  - Single-doctor and hospital-wide holiday management.
  - Doctor unavailable periods overlap prevention.
  - Schedule capacity KPI summary.
- **`tests/backend/test_department_booking_eligibility.py` (339 lines):**
  - Immediate booking rejection if doctor's assigned department is inactive.
  - Slot suppression for doctors in inactive departments.
  - Reschedule rejection to doctor in inactive department.

### Identified Test Coverage Gaps for Extracted Microservice
1. **Multi-Role Concurrency:** Test concurrent booking where one user has `RECEPTIONIST` and the other has `PATIENT` role.
2. **Cross-Service Rescheduling to Inactive Doctor:** Rejection when destination doctor becomes inactive between request dispatch and transaction execution.
3. **Database Disconnection Recovery:** Verification of proper HTTP 503 / graceful degradation during database retry intervals.
4. **Standalone FastAPI Verification:** Complete pytest suite running against `services/appointment-service` without requiring the monolith or Django settings.

---

## 10. Extraction Risks, Architectural Gotchas & Recommendations

| Risk Item | Severity | Likelihood | Technical Description | Mitigation / Architectural Decision |
| :--- | :---: | :---: | :--- | :--- |
| **Cross-Service Foreign Key Constraints** | High | Low | `appointments` references `doctor_profiles`, `patient_profiles`, and `users`. In a shared MySQL DB, InnoDB enforces these physical constraints. | In Phase 5 transitional shared DB, preserve existing MySQL foreign keys. Target SQLAlchemy models define `ForeignKey` pointing to existing tables. |
| **Row Locking Across Service Boundaries** | Critical | Med | Monolith locks `DoctorProfile` row inside `book_appointment()`. In a future decoupled DB, this cross-service row lock will break. | For Phase 5B shared DB, retain row lock. Add secondary slot-level locking or MySQL named advisory locks (`GET_LOCK`) to ensure seamless transition to Phase 8 decoupled DBs. |
| **TOCTOU Slot Collision** | High | Med | Slot appears available in UI; between UI selection and backend commit, another patient books the slot. | Enforce atomic re-validation inside `transaction.atomic()` with exclusive row locking. Competing request receives HTTP 409 Conflict. |
| **Protected Delete on Consultation Cascade** | Med | Low | Attempting to delete an appointment that has an active consultation fails due to `ON DELETE RESTRICT`. | Do not expose hard appointment deletion endpoints. Cancel appointments via soft-state `status='CANCELLED'`. |
| **Notification Coupling** | Med | Low | `NotificationService` calls Django ORM inside transaction commit hooks. | In the extracted microservice, decouple notification triggers via non-blocking HTTP dispatch, background worker, or transactional outbox pattern. |
| **Inactive Department Booking Bypass** | High | Low | Doctor is active but department was deactivated. Slot must not be bookable. | Mirror Phase 5B department eligibility invariant in the extracted appointment booking engine. |

---

## 11. Audit Conclusion & Next Steps

The architecture audit of the Appointment Service is complete. The scheduling, slot calculation, booking, rescheduling, and cancellation lifecycles are thoroughly mapped and understood.

**Recommendation:** Proceed to draft the database mapping, API contract specification, and phased extraction plan. Upon user approval, commence Phase 5B implementation on a new branch `feature/appointment-service`.

