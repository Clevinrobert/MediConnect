# Appointment Service — Security Architecture & RBAC Specification

## 1. Authentication Architecture

The Appointment Service (Port 8003) relies on cryptographically verified JWT bearer tokens issued by the authoritative **Identity Service** (Port 8001).

### Key Security Principles
- **Stateless Verification:** The Appointment Service does not query the Identity Service database or user table to validate incoming tokens.
- **HMAC SHA-256 Signature Check:** Every incoming request with an `Authorization: Bearer <token>` header is decoded and verified using the shared application secret (`DJANGO_SECRET_KEY` / `JWT_SECRET`).
- **Expiry Enforcement:** Tokens past their `exp` timestamp are rejected immediately with HTTP 401 Unauthorized.
- **Role Extraction & Normalization:** Roles extracted from claims (`roles` list or `role` string) are normalized to standard upper-case `RoleEnum` values (`PATIENT`, `DOCTOR`, `RECEPTIONIST`, `ADMIN`).

---

## 2. Role-Based Access Control (RBAC) Matrix

| Endpoint | PATIENT | DOCTOR | RECEPTIONIST | ADMIN | Public |
|---|---|---|---|---|---|
| `GET /api/v1/doctors/{id}/available-slots` | Allowed | Allowed | Allowed | Allowed | Allowed |
| `GET /api/v1/departments/{id}/available-slots` | Allowed | Allowed | Allowed | Allowed | Allowed |
| `POST /api/v1/appointments` | Own only | Denied | Any patient | Any patient | Denied |
| `GET /api/v1/appointments` | Own only | Own patients | All | All | Denied |
| `GET /api/v1/appointments/{id}` | Own only | Own patients | All (Masked) | All (Masked) | Denied |
| `POST /api/v1/appointments/{id}/reschedule` | Own only | Denied | Allowed | Allowed | Denied |
| `POST /api/v1/appointments/{id}/cancel` | Own only | Own schedule | Allowed | Allowed | Denied |
| `GET /api/v1/doctor/schedules` | Denied | Own schedule | Denied | Any doctor | Denied |
| `POST /api/v1/doctor/schedules` | Denied | Own schedule | Denied | Any doctor | Denied |
| `PUT /api/v1/doctor/schedules/{id}` | Denied | Own schedule | Denied | Any doctor | Denied |
| `DELETE /api/v1/doctor/schedules/{id}` | Denied | Own schedule | Denied | Any doctor | Denied |
| `POST /api/v1/doctor/schedules/{id}/breaks` | Denied | Own schedule | Denied | Any doctor | Denied |
| `DELETE /api/v1/doctor/schedules/{id}/breaks/{bid}`| Denied | Own schedule | Denied | Any doctor | Denied |
| `GET /api/v1/doctor/holidays` | Denied | Own / Hospital | Denied | Any doctor | Denied |
| `POST /api/v1/doctor/holidays` | Denied | Own schedule | Denied | Any doctor | Denied |
| `DELETE /api/v1/doctor/holidays/{id}` | Denied | Own schedule | Denied | Any doctor | Denied |
| `GET /api/v1/doctor/unavailabilities` | Denied | Own schedule | Denied | Any doctor | Denied |
| `POST /api/v1/doctor/unavailabilities` | Denied | Own schedule | Denied | Any doctor | Denied |
| `DELETE /api/v1/doctor/unavailabilities/{id}` | Denied | Own schedule | Denied | Any doctor | Denied |
| `GET /api/v1/admin/appointments` | Denied | Denied | All (Masked) | All (Masked) | Denied |
| `GET /api/v1/admin/appointments/{id}` | Denied | Denied | Detail (Masked)| Detail (Masked)| Denied |
| `POST /api/v1/admin/appointments/{id}/status` | Denied | Denied | Non-clinical | Non-clinical | Denied |
| `GET /api/v1/admin/schedules/kpis` | Denied | Denied | Allowed | Allowed | Denied |
| `POST /api/v1/admin/schedules/hospital-holidays` | Denied | Denied | Denied | Allowed | Denied |
| `POST /api/v1/admin/schedules/shifts` | Denied | Denied | Denied | Allowed | Denied |
| `DELETE /api/v1/admin/schedules/shifts/{id}` | Denied | Denied | Denied | Allowed | Denied |
| `GET /health`, `GET /ready` | Allowed | Allowed | Allowed | Allowed | Allowed |

---

## 3. Privacy & Clinical Field Masking Invariant

MediConnect enforces strict data minimization between administrative staff and medical professionals:

1. **Masking of `reason_for_visit`:**
   - Administrative endpoints (`GET /api/v1/admin/appointments` and `GET /api/v1/admin/appointments/{id}`) explicitly serialize `reason_for_visit` as `None` / `null`.
   - Receptionists and billing administrators do not receive clinical chief complaints or visit justifications.
2. **Clinical Notes Exclusion:**
   - No clinical diagnoses, doctor treatment notes, or medical history summaries are exposed in any appointment schema.
3. **Restricted Status State Transitions:**
   - Administrative staff may transition appointments only to operational states: `CONFIRMED`, `NO_SHOW`, or `CANCELLED`.
   - Attempts by administrative staff to transition appointments to `IN_PROGRESS` or `COMPLETED` are rejected with HTTP 400 Bad Request, reserving medical consultation lifecycles exclusively for clinical staff.

