# MediConnect — Appointment Service API Contract & Endpoint Mapping

**Document ID:** MEDICONNECT-ARCH-009  
**Revision:** 1.0 (Phase 5A Comprehensive Architecture Audit)  
**Phase:** Phase 5A — API Contract & Specification  
**Status:** Audit Complete / Awaiting User Approval for Phase 5B Extraction  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. API Architecture & Routing Strategy

The extracted **Appointment Service** (`services/appointment-service`) exposes a dedicated, high-performance RESTful API built on **FastAPI (ASGI)**. It replaces all appointment and doctor scheduling responsibilities from the monolithic FastAPI router while providing backing endpoints for Django frontend views.

### Standard Conventions
- **Base Prefix:** `/api/v1` for business domain routes.
- **Microservice Port:** Dedicated container port `8003`.
- **Health & Diagnostics:** `/health` (liveness) and `/ready` (readiness with database ping).
- **Authentication:** Bearer token (`Authorization: Bearer <token>`) passed in HTTP headers, validated using the shared HMAC-SHA256 signature and PBKDF2 claims established in `identity-service`.
- **Content Type:** `application/json` for all request and response payloads.
- **Time/Date Formats:** ISO-8601 strings: Dates as `YYYY-MM-DD`, Times as `HH:MM`, Datetimes as `YYYY-MM-DDTHH:MM:SSZ`.

---

## 2. Comprehensive Endpoint Inventory & Monolith Mapping

The extracted service hosts 24 distinct endpoints grouped into five functional domain routers plus root diagnostics:

```mermaid
flowchart LR
    Client["Client (Frontend / Ingress)"] --> Gateway["API Gateway / Routing"]
    Gateway --> R1["/api/v1/appointments\n(Core Bookings)"]
    Gateway --> R2["/api/v1/doctors\n(Availability & Slots)"]
    Gateway --> R3["/api/v1/doctors/me\n(Doctor Self-Service Schedules)"]
    Gateway --> R4["/api/v1/admin/appointments\n(Admin Appointment Oversight)"]
    Gateway --> R5["/api/v1/admin/schedules\n(Admin Schedule & Capacity Management)"]
    Gateway --> R6["/health & /ready\n(Kubernetes Probes)"]
```

### Full Endpoint Specification Matrix

| Method | Monolith URL Path | Microservice URL Path | Allowed Roles | Description & Concurrency Behavior |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/appointments` | `/api/v1/appointments` | `PATIENT`, `RECEPTIONIST`, `ADMIN` | Atomically books an appointment. Acquires row lock, validates slots/breaks/holidays, prevents double booking. |
| `GET` | `/api/v1/appointments` | `/api/v1/appointments` | `PATIENT`, `DOCTOR`, `RECEPTIONIST`, `ADMIN` | Role-filtered appointment listing (Patient sees own, Doctor sees assigned, Receptionist/Admin has operational oversight). |
| `GET` | `/api/v1/appointments/{id}` | `/api/v1/appointments/{id}` | `PATIENT`, `DOCTOR`, `RECEPTIONIST`, `ADMIN` | Retrieves single appointment detail with strict ownership verification. Masked for Admins. |
| `PUT` | `/api/v1/appointments/{id}/reschedule` | `/api/v1/appointments/{id}/reschedule` | `PATIENT`, `RECEPTIONIST`, `ADMIN` | Reschedules appointment with ordered row-level locking. Excludes current booking from destination slot conflict check. |
| `POST` | `/api/v1/appointments/{id}/cancel` | `/api/v1/appointments/{id}/cancel` | `PATIENT`, `RECEPTIONIST`, `ADMIN` | Cancels appointment, sets `CANCELLED`, immediately releases slot for re-booking. |
| `GET` | `/api/v1/doctors/{id}/available-slots` | `/api/v1/doctors/{id}/available-slots` | Public / All Roles | Computes bookable slots for a doctor on a specific date. Excludes past times, breaks, holidays, active bookings. |
| `GET` | `/api/v1/doctors/me/schedules` | `/api/v1/doctors/me/schedules` | `DOCTOR` | Retrieves authenticated doctor's working shifts sorted by weekday and start time. |
| `POST` | `/api/v1/doctors/me/schedules` | `/api/v1/doctors/me/schedules` | `DOCTOR` | Creates a new working schedule shift with overlap detection for the authenticated doctor. |
| `DELETE`| `/api/v1/doctors/me/schedules/{id}` | `/api/v1/doctors/me/schedules/{id}` | `DOCTOR` | Deletes a working shift owned by the authenticated doctor. Historical appointments preserved. |
| `GET` | `/api/v1/doctors/me/breaks` | `/api/v1/doctors/me/breaks` | `DOCTOR` | Retrieves authenticated doctor's scheduled breaks. |
| `POST` | `/api/v1/doctors/me/breaks` | `/api/v1/doctors/me/breaks` | `DOCTOR` | Registers a recurring or day-specific break inside working shift boundaries. |
| `DELETE`| `/api/v1/doctors/me/breaks/{id}` | `/api/v1/doctors/me/breaks/{id}` | `DOCTOR` | Deletes a scheduled break owned by the authenticated doctor. |
| `GET` | `/api/v1/doctors/me/holidays` | `/api/v1/doctors/me/holidays` | `DOCTOR` | Retrieves declared holidays for the authenticated doctor. |
| `POST` | `/api/v1/doctors/me/holidays` | `/api/v1/doctors/me/holidays` | `DOCTOR` | Declares a calendar holiday/day off, suppressing slot generation for that date. |
| `DELETE`| `/api/v1/doctors/me/holidays/{id}` | `/api/v1/doctors/me/holidays/{id}` | `DOCTOR` | Removes a registered holiday owned by the doctor. |
| `GET` | `/api/v1/doctors/me/unavailable-periods` | `/api/v1/doctors/me/unavailable-periods` | `DOCTOR` | Retrieves unavailable date-time intervals for the authenticated doctor. |
| `POST` | `/api/v1/doctors/me/unavailable-periods` | `/api/v1/doctors/me/unavailable-periods` | `DOCTOR` | Registers an unavailable time block with reason and overlap validation. |
| `GET` | `/api/v1/admin/appointments/kpi` | `/api/v1/admin/appointments/kpi` | `ADMIN` | Retrieves real-time hospital appointment statistics, department breakdowns, and top doctor volume. |
| `GET` | `/api/v1/admin/appointments` | `/api/v1/admin/appointments` | `ADMIN` | Master paginated appointment list with multi-criteria filtering. Clinical notes masked. |
| `GET` | `/api/v1/admin/appointments/{id}` | `/api/v1/admin/appointments/{id}` | `ADMIN` | Detailed administrative logistics for single appointment including audit trail. Clinical details masked. |
| `POST` | `/api/v1/admin/appointments/{id}/reschedule` | `/api/v1/admin/appointments/{id}/reschedule` | `ADMIN` | Administrative rescheduling with multi-doctor lock ordering and conflict checking. |
| `POST` | `/api/v1/admin/appointments/{id}/cancel` | `/api/v1/admin/appointments/{id}/cancel` | `ADMIN` | Administrative cancellation requiring mandatory reason. Releases slot immediately. |
| `PATCH`| `/api/v1/admin/appointments/{id}/status` | `/api/v1/admin/appointments/{id}/status` | `ADMIN` | Administrative status state machine transitions (`CONFIRMED`, `NO_SHOW`, `CANCELLED`). Rejects `IN_PROGRESS`/`COMPLETED`. |
| `GET` | `/api/v1/admin/schedules/kpi` | `/api/v1/admin/schedules/kpi` | `ADMIN` | Capacity KPI summary (total shifts, breaks, upcoming holidays, active unavailabilities, active doctors). |
| `GET` | `/api/v1/admin/schedules` | `/api/v1/admin/schedules` | `ADMIN` | Master list of all doctor working schedules with filtering. |
| `POST` | `/api/v1/admin/schedules` | `/api/v1/admin/schedules` | `ADMIN` | Creates a working schedule shift for any doctor. |
| `PUT` | `/api/v1/admin/schedules/{id}` | `/api/v1/admin/schedules/{id}` | `ADMIN` | Updates an existing doctor working schedule shift. |
| `PATCH`| `/api/v1/admin/schedules/{id}/status` | `/api/v1/admin/schedules/{id}/status` | `ADMIN` | Toggles or sets active status of a schedule shift. |
| `DELETE`| `/api/v1/admin/schedules/{id}` | `/api/v1/admin/schedules/{id}` | `ADMIN` | Deletes a working schedule shift. Booked appointments preserved. |
| `GET` | `/api/v1/admin/schedules/breaks` | `/api/v1/admin/schedules/breaks` | `ADMIN` | Lists scheduled doctor breaks across the hospital. |
| `POST` | `/api/v1/admin/schedules/breaks` | `/api/v1/admin/schedules/breaks` | `ADMIN` | Creates a scheduled break for any doctor. |
| `GET` | `/api/v1/admin/schedules/holidays` | `/api/v1/admin/schedules/holidays` | `ADMIN` | Lists declared holidays with doctor and department details. |
| `POST` | `/api/v1/admin/schedules/holidays` | `/api/v1/admin/schedules/holidays` | `ADMIN` | Creates single doctor holiday or atomic hospital-wide closure across all active doctors. |
| `DELETE`| `/api/v1/admin/schedules/holidays/{id}` | `/api/v1/admin/schedules/holidays/{id}` | `ADMIN` | Removes a registered holiday by ID. |
| `GET` | `/api/v1/admin/schedules/unavailable-periods` | `/api/v1/admin/schedules/unavailable-periods` | `ADMIN` | Lists doctor unavailable periods. |
| `POST` | `/api/v1/admin/schedules/unavailable-periods` | `/api/v1/admin/schedules/unavailable-periods` | `ADMIN` | Registers an unavailable period for any doctor. |
| `GET` | `/health` | `/health` | Unauthenticated | Liveness probe: returns `{ "status": "healthy", "service": "appointment-service" }`. |
| `GET` | `/ready` | `/ready` | Unauthenticated | Readiness probe: executes `SELECT 1` on MySQL. Returns 200 OK or 503 Service Unavailable. |

---

## 3. Data Contracts & Pydantic Schemas

### Core Booking Schemas (`schemas/scheduling.py`)

#### `AppointmentCreateSchema`
```python
class AppointmentCreateSchema(BaseModel):
    doctor_id: int = Field(..., description="Target doctor profile ID")
    appointment_date: date = Field(..., description="Appointment date (YYYY-MM-DD)")
    start_time: str = Field(..., description="Format HH:MM (e.g. 10:00)")
    end_time: str = Field(..., description="Format HH:MM (e.g. 10:30)")
    appointment_type: str = Field("IN_PERSON", description="'IN_PERSON' or 'TELEHEALTH'")
    reason_for_visit: str = Field("", description="Reason for visit or symptoms")
    patient_id: Optional[int] = Field(None, description="Mandatory when booked by Receptionist or Admin")
```

#### `AppointmentResponseSchema`
```python
class AppointmentResponseSchema(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    patient_email: str
    doctor_id: int
    doctor_name: str
    department_name: str
    appointment_date: str
    start_time: str
    end_time: str
    appointment_type: str
    status: str
    reason_for_visit: Optional[str] = None
    cancellation_reason: Optional[str] = ""
    consultation_id: Optional[int] = None
    consultation_status: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
```

#### `AppointmentRescheduleSchema`
```python
class AppointmentRescheduleSchema(BaseModel):
    new_date: date = Field(..., description="New target date")
    new_start_time: str = Field(..., description="New start time HH:MM")
    new_end_time: str = Field(..., description="New end time HH:MM")
    new_doctor_id: Optional[int] = Field(None, description="Optional new doctor profile ID")
```

#### `AvailableSlotSchema`
```python
class AvailableSlotSchema(BaseModel):
    doctor_id: int
    date: str
    start_time: str
    end_time: str
    slot_duration_minutes: int
    is_telehealth_available: bool
```

### Administrative Oversight Schemas (`schemas/admin_appointments.py`)

#### `AdminAppointmentPageSchema`
```python
class AdminAppointmentItemSchema(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    patient_email: str
    doctor_id: int
    doctor_name: str
    doctor_username: str
    doctor_license: str
    department_id: Optional[int] = None
    department_name: str
    appointment_date: str
    start_time: str
    end_time: str
    appointment_type: str
    status: str
    reason_for_visit: Optional[str] = None  # Strictly masked for operational admins
    cancellation_reason: Optional[str] = ""
    cancelled_by: Optional[str] = None
    cancelled_at: Optional[str] = None
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

class AdminAppointmentPageSchema(BaseModel):
    items: List[AdminAppointmentItemSchema]
    total: int
    page: int
    page_size: int
    total_pages: int
```

#### `AdminAppointmentStatusUpdateSchema`
```python
class AdminAppointmentStatusUpdateSchema(BaseModel):
    status: str = Field(..., description="Target status ('CONFIRMED', 'NO_SHOW', 'CANCELLED')")
    reason: Optional[str] = Field("", description="Mandatory when status is 'CANCELLED'")
```

---

## 4. Role-Based Authorization & Security Policy

### Authorization Rules Matrix
1. **Token Processing:**
   - Every request to `/api/v1/appointments` and `/api/v1/admin/*` extracts and decodes the JWT bearer token via `get_current_user` dependency.
   - Extracts `id`, `username`, and `roles: List[str]`.
2. **Access Control Invariants:**
   - **`PATIENT` User:**
     - May book appointments only for their own patient profile.
     - May list and view only their own appointments.
     - May reschedule or cancel only their own appointments.
     - Is denied from all `/admin/*` and `/doctors/me/*` routes.
   - **`DOCTOR` User:**
     - May manage only their own working shifts, breaks, holidays, and unavailabilities (`/doctors/me/*`).
     - May list appointments assigned to them.
     - Cannot directly book appointments through patient endpoints.
   - **`RECEPTIONIST` User:**
     - May book appointments on behalf of any patient (`patient_id` parameter required).
     - May view daily hospital appointment lists across doctors.
     - May confirm appointments or cancel with reason.
     - Is denied access to doctor personal schedule management.
   - **`ADMIN` User:**
     - Has full oversight across all hospital appointments and schedules.
     - May trigger hospital-wide holiday declarations.
     - Can execute administrative rescheduling and cancellations.
     - Cannot set consultation statuses (`IN_PROGRESS`, `COMPLETED`).
     - Clinical notes and reasons for visit are strictly masked in responses.

---

## 5. Error Handling & HTTP Status Code Matrix

The microservice follows consistent RFC 7807 compliant error responses:

| HTTP Status | Error Type | Scenario / Cause |
| :---: | :--- | :--- |
| **`200 OK`** | Success | Query retrieved, appointment updated, or slot computed. |
| **`201 Created`** | Success | New appointment booked, schedule created, break added, holiday registered. |
| **`204 No Content`** | Success | Schedule, break, holiday, or unavailable period successfully deleted. |
| **`400 Bad Request`** | Validation Error | Start time precedes end time, past date supplied, invalid status transition, missing patient ID. |
| **`401 Unauthorized`** | Authentication Failure | Missing or malformed Authorization header, expired token, invalid HMAC signature. |
| **`403 Forbidden`** | Authorization Failure | Patient attempting to view another patient's appointment, non-admin calling admin endpoint. |
| **`404 Not Found`** | Resource Missing | Appointment ID, Doctor ID, Schedule ID, or Break ID does not exist. |
| **`409 Conflict`** | Double-Booking / Overlap | Target slot already booked by competing request, overlaps with break, holiday, or unavailability. |
| **`422 Unprocessable`** | Schema Validation Failure | Pydantic validation failure on request payload format or missing required fields. |
| **`500 Internal Error`** | Server Fault | Unhandled exception or unexpected database failure (logged with stack trace). |
| **`503 Service Unavail`** | Database Unavailable | `/ready` probe fails to connect to MySQL database server. |

