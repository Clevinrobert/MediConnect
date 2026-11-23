# Appointment Service — API Mapping Specification

## 1. Overview

The **Appointment Service** (Port 8003) replaces and enhances all appointment booking, rescheduling, cancellation, slot generation, doctor shift scheduling, break administration, and administrative appointment management endpoints formerly implemented in the Django monolith and monolith routers.

Base URL: `http://localhost:8003/api/v1`

---

## 2. Complete Endpoint Inventory

### 2.1 Public & Patient Slot Availability Endpoints

| HTTP Method | Route | Auth / Role | Description |
|---|---|---|---|
| `GET` | `/doctors/{doctor_id}/available-slots` | Optional / Any | Real-time computation of available bookable slots for a doctor on a given `date` (YYYY-MM-DD). Excludes breaks, holidays, unavailabilities, existing active bookings, past times, and inactive departments. |
| `GET` | `/departments/{department_id}/available-slots` | Optional / Any | Aggregated available slots across all active doctors belonging to the specified department for a given `date`. |

### 2.2 Appointment Booking & Lifecycle Endpoints

| HTTP Method | Canonical Route | Compatibility Alias | Auth / Role | Description |
|---|---|---|---|---|
| `POST` | `/appointments` | — | PATIENT, RECEPTIONIST, ADMIN | Create a new appointment booking. Pessimistically locks doctor schedule, validates intervals, checks conflict, and creates record in `PENDING` or `CONFIRMED` status. |
| `GET` | `/appointments` | — | PATIENT, DOCTOR, RECEPTIONIST, ADMIN | List appointments with role-scoped filtering (patients see own; doctors see own schedule; receptionists/admins see all). |
| `GET` | `/appointments/{id}` | — | PATIENT, DOCTOR, RECEPTIONIST, ADMIN | Retrieve appointment detail with role-scoped ownership authorization and clinical field masking for administrative staff. |
| `PUT` | `/appointments/{id}/reschedule` | `POST /appointments/{id}/reschedule` | PATIENT, RECEPTIONIST, ADMIN | Reschedule an appointment to a new date, time, or doctor. Uses deterministic ascending lock ordering across doctors to prevent deadlocks. Supported via both PUT and POST. |
| `POST` | `/appointments/{id}/cancel` | — | PATIENT, DOCTOR, RECEPTIONIST, ADMIN | Soft-cancel an appointment, record cancellation reason, user ID, and timestamp, immediately releasing the slot for re-booking. |

### 2.3 Doctor Shift & Availability Management Endpoints

All doctor endpoints support both the canonical `/doctors/me/...` prefix and the legacy monolith `/doctor/...` compatibility alias.

| HTTP Method | Canonical Route | Compatibility Alias | Auth / Role | Description |
|---|---|---|---|---|
| `GET` | `/doctors/me/schedules` | `/doctor/schedules` | DOCTOR, ADMIN | List shift schedules (weekly recurring days of week) for the authenticated doctor. |
| `POST` | `/doctors/me/schedules` | `/doctor/schedules` | DOCTOR, ADMIN | Create a weekly shift schedule (e.g., Monday 09:00 - 17:00, 30 min slots). |
| `PUT` | `/doctors/me/schedules/{id}` | `/doctor/schedules/{id}` | DOCTOR, ADMIN | Update shift start time, end time, slot duration, or active toggle. |
| `DELETE` | `/doctors/me/schedules/{id}` | `/doctor/schedules/{id}` | DOCTOR, ADMIN | Remove a recurring shift schedule. |
| `POST` | `/doctors/me/schedules/{id}/breaks` | `/doctor/schedules/{id}/breaks` | DOCTOR, ADMIN | Define an intraday intermission/break (e.g., Lunch 13:00 - 14:00) tied to a shift schedule. |
| `DELETE` | `/doctors/me/schedules/{id}/breaks/{bid}`| `/doctor/schedules/{id}/breaks/{bid}` | DOCTOR, ADMIN | Remove a break from a shift schedule. |
| `GET` | `/doctors/me/holidays` | `/doctor/holidays` | DOCTOR, ADMIN | Retrieve declared full-day leaves and holidays. |
| `POST` | `/doctors/me/holidays` | `/doctor/holidays` | DOCTOR, ADMIN | Declare a single-day doctor leave. |
| `DELETE` | `/doctors/me/holidays/{id}` | `/doctor/holidays/{id}` | DOCTOR, ADMIN | Cancel or remove a declared doctor holiday. |
| `GET` | `/doctors/me/unavailable-periods` | `/doctor/unavailabilities`, `/doctor/unavailable-periods` | DOCTOR, ADMIN | Retrieve temporary intraday or multi-day unavailability windows. |
| `POST` | `/doctors/me/unavailable-periods` | `/doctor/unavailabilities`, `/doctor/unavailable-periods` | DOCTOR, ADMIN | Declare temporary unavailability (e.g., Surgery, Training, Conference). |
| `DELETE` | `/doctors/me/unavailable-periods/{id}` | `/doctor/unavailabilities/{id}`, `/doctor/unavailable-periods/{id}` | DOCTOR, ADMIN | Remove a declared unavailability window. |

### 2.4 Administrative & Receptionist Operational Endpoints

| HTTP Method | Canonical Route | Compatibility Alias | Auth / Role | Description |
|---|---|---|---|---|
| `GET` | `/admin/appointments` | — | RECEPTIONIST, ADMIN | Filtered appointment oversight across all doctors and departments. Sensitive clinical notes are strictly masked (`reason_for_visit = null`). |
| `GET` | `/admin/appointments/{id}` | — | RECEPTIONIST, ADMIN | Administrative detail view with clinical masking enforced. |
| `POST` | `/admin/appointments/{id}/status` | — | RECEPTIONIST, ADMIN | Administrative status updates: `CONFIRMED`, `NO_SHOW`, `CANCELLED`. Transitions to `IN_PROGRESS` or `COMPLETED` are rejected with HTTP 400. |
| `GET` | `/admin/appointments/kpi/summary` | — | RECEPTIONIST, ADMIN | Operational statistics: total appointments, pending, confirmed, cancelled, completed, and no-show counts. |
| `POST` | `/admin/schedules/holidays` | `POST /admin/schedules/hospital-holidays` | ADMIN | Declare hospital-wide holiday across all active doctors, suppressing booking slots on that date. |
| `GET` | `/admin/schedules` | — | ADMIN | Filtered schedule oversight across all doctors. |
| `POST` | `/admin/schedules` | — | ADMIN | Administrative assignment of recurring shifts to any doctor. |
| `DELETE` | `/admin/schedules/{id}` | — | ADMIN | Administrative deletion of doctor shifts. |
| `GET` | `/admin/schedules/kpi` | `/admin/schedules/kpis` | RECEPTIONIST, ADMIN | Operational schedule metrics: weekly shifts, active breaks, upcoming holidays. |

### 2.5 Health & Liveness Endpoints

| HTTP Method | Route | Auth / Role | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Service liveness probe. Returns status and timestamp. |
| `GET` | `/ready` | Public | Database connectivity readiness probe. Verifies active SQL query execution. |

---

## 3. Monolith Migration Cross-Reference

| Original Monolith Component | Extracted Appointment Service Route | Compatibility Status |
|---|---|---|
| `GET /api/v1/appointments/doctor/{id}/available-slots` | `GET /api/v1/doctors/{id}/available-slots` | Verified |
| `POST /api/v1/appointments/` | `POST /api/v1/appointments` | Verified |
| `GET /api/v1/appointments/` | `GET /api/v1/appointments` | Verified |
| `GET /api/v1/appointments/{id}/` | `GET /api/v1/appointments/{id}` | Verified |
| `POST /api/v1/appointments/{id}/reschedule/` | `PUT /api/v1/appointments/{id}/reschedule` & `POST /api/v1/appointments/{id}/reschedule` | Both PUT & POST supported |
| `POST /api/v1/appointments/{id}/cancel/` | `POST /api/v1/appointments/{id}/cancel` | Verified |
| `GET /api/v1/doctor/schedules/` | `GET /api/v1/doctors/me/schedules` & `GET /api/v1/doctor/schedules` | Both prefixes supported |
| `POST /api/v1/doctor/schedules/` | `POST /api/v1/doctors/me/schedules` & `POST /api/v1/doctor/schedules` | Both prefixes supported |
| `POST /api/v1/doctor/schedules/{id}/breaks/` | `POST /api/v1/doctors/me/schedules/{id}/breaks` & `POST /api/v1/doctor/schedules/{id}/breaks` | Both prefixes supported |
| `GET /api/v1/doctor/holidays/` | `GET /api/v1/doctors/me/holidays` & `GET /api/v1/doctor/holidays` | Both prefixes supported |
| `POST /api/v1/doctor/holidays/` | `POST /api/v1/doctors/me/holidays` & `POST /api/v1/doctor/holidays` | Both prefixes supported |
| `GET /api/v1/doctor/unavailabilities/` | `GET /api/v1/doctors/me/unavailable-periods` & `GET /api/v1/doctor/unavailabilities` | Both supported |
| `POST /api/v1/doctor/unavailabilities/` | `POST /api/v1/doctors/me/unavailable-periods` & `POST /api/v1/doctor/unavailabilities` | Both supported |
| `GET /api/v1/admin/appointments/` | `GET /api/v1/admin/appointments` | Verified |
| `POST /api/v1/admin/appointments/{id}/status/` | `POST /api/v1/admin/appointments/{id}/status` | Verified |
| `GET /api/v1/admin/schedule-kpis/` | `GET /api/v1/admin/schedules/kpi` | Verified |
| `POST /api/v1/admin/hospital-holidays/` | `POST /api/v1/admin/schedules/holidays` & `POST /admin/schedules/hospital-holidays` | Both supported |
