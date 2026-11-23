# MediConnect — Code-to-Service Mapping Specification

**Document ID:** MEDICONNECT-ARCH-003  
**Revision:** 2.0 (Post-Audit Review & Corrections)  
**Phase:** Phase 1 — Architecture Specification & Refinements  
**Status:** Approved in Principle / Pending Final Review  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Overview & Extraction Principles

This specification defines the definitive, granular mapping between every existing model, service class, controller view, API endpoint, and test file in the `MediConnect` codebase and its target destination in the **four-service + frontend** architecture:

1. `identity-service`
2. `patient-provider-service`
3. `appointment-service`
4. `clinical-service`
5. `mediconnect-frontend`
6. **Supporting Capabilities** (Internal Background Modules / Workers)

---

## 2. Global Codebase Mapping Matrix

| Original Source Path | Primary Component / Model | Target Destination | Notes & Migration Details |
| :--- | :--- | :--- | :--- |
| **IDENTITY & AUTHENTICATION DOMAIN** | | | |
| `backend/django_app/apps/accounts/models.py` | `User`, `Role`, `UserRole` | `services/identity-service/` | Authoritative models for user credentials, roles, and assignments. |
| `backend/shared/services/auth_service.py` | `AuthService` (PBKDF2 & HMAC tokens) | `services/identity-service/` | Password hashing & token issuance; auth validation shared via SDK. |
| `backend/shared/services/user_service.py` | `UserService` | `services/identity-service/` | User CRUD, credential validation, admin user provisioning. |
| `backend/fastapi_app/api/v1/auth.py` | `POST /token`, `GET /me` | `services/identity-service/` | Identity contract endpoints. |
| `backend/fastapi_app/api/v1/admin_users.py` | `GET/POST/PUT/PATCH /admin/users` | `services/identity-service/` | Administrative user lifecycle API. |
| `backend/django_app/apps/accounts/management/commands/seed_roles.py` | Role provisioning command | `services/identity-service/` | Initial seed script for system roles. |
| **PATIENT & PROVIDER TAXONOMY DOMAIN** | | | |
| `backend/django_app/apps/core/models.py` | `Department`, `Speciality` | `services/patient-provider-service/` | Clinical taxonomy models. |
| `backend/django_app/apps/core/models.py` | `PatientProfile`, `DoctorProfile`, `DoctorSpeciality`, `ReceptionistProfile`, `AdminProfile` | `services/patient-provider-service/` | User role profile extensions and practice credentials. |
| `backend/shared/services/department_service.py`| `DepartmentService` | `services/patient-provider-service/` | Department and speciality business logic. |
| `backend/shared/services/profile_service.py` | `ProfileService` | `services/patient-provider-service/` | Profile management and doctor directory search. |
| `backend/shared/services/patient_service.py` | `PatientService` | `services/patient-provider-service/` | Patient search, demographics, registration. |
| `backend/fastapi_app/api/v1/departments.py` | `/departments/*` | `services/patient-provider-service/` | Taxonomy REST API. |
| `backend/fastapi_app/api/v1/doctors.py` | `/doctors/*` | `services/patient-provider-service/` | Public doctor directory & self-profile API. |
| `backend/fastapi_app/api/v1/patients.py` | `/patients/*` | `services/patient-provider-service/` | Patient registry & demographic API. |
| `backend/fastapi_app/api/v1/admin_doctors.py` | `/admin/doctors/*` | `services/patient-provider-service/` | Doctor administrative credentialing API. |
| `backend/django_app/apps/core/management/commands/seed_phase2_data.py` | Taxonomy & profile seeding | `services/patient-provider-service/` | Seed script for departments & demo doctors. |
| **SCHEDULING & APPOINTMENT DOMAIN** | | | |
| `backend/django_app/apps/core/models.py` | `DoctorSchedule`, `DoctorBreak`, `DoctorHoliday`, `DoctorUnavailablePeriod` | `services/appointment-service/` | Doctor availability calendars & capacity rules. |
| `backend/django_app/apps/core/models.py` | `Appointment` | `services/appointment-service/` | Booking records, status lifecycle, cancellation reasons. |
| `backend/shared/services/scheduling_service.py` | `SchedulingService` | `services/appointment-service/` | Shift management & dynamic slot calculation engine. |
| `backend/shared/services/appointment_service.py`| `AppointmentService` | `services/appointment-service/` | **Atomic booking engine with row-level locking (`select_for_update`)**. |
| `backend/fastapi_app/api/v1/schedules.py` | `/doctors/me/schedules`, `breaks`, `holidays` | `services/appointment-service/` | Doctor shift & calendar REST API. |
| `backend/fastapi_app/api/v1/availability.py` | `/doctors/{id}/available-slots` | `services/appointment-service/` | Real-time conflict-free slot calculation API. |
| `backend/fastapi_app/api/v1/appointments.py` | `/appointments/*` | `services/appointment-service/` | Concurrency-safe booking REST API. |
| `backend/fastapi_app/api/v1/admin_schedules.py` | `/admin/schedules/*` | `services/appointment-service/` | Admin capacity management API. |
| `backend/fastapi_app/api/v1/admin_appointments.py`| `/admin/appointments/*` | `services/appointment-service/` | Admin appointment oversight API. |
| `backend/django_app/apps/core/management/commands/seed_phase3_data.py` | Schedule & appointment seeding | `services/appointment-service/` | Seed script for shifts and demo bookings. |
| **CLINICAL & PRESCRIPTION DOMAIN** | | | |
| `backend/django_app/apps/core/models.py` | `Consultation`, `ConsultationAmendment` | `services/clinical-service/` | Clinical encounters & immutable notes. |
| `backend/django_app/apps/core/models.py` | `Prescription`, `PrescriptionItem`, `PrescriptionDocument` | `services/clinical-service/` | Electronic prescriptions & PDF metadata. |
| `backend/django_app/apps/core/models.py` | `ClinicalAuditLog` | `services/clinical-service/` | Append-only clinical audit records. |
| `backend/django_app/apps/core/migrations/0005_add_clinical_audit_triggers.py` | SQL triggers for audit log | `services/clinical-service/` | Enforces `trg_clinical_audit_no_update/delete`. |
| `backend/shared/services/consultation_service.py` | `ConsultationService` | `services/clinical-service/` | Encounter lifecycle & clinical privacy rules. |
| `backend/shared/services/prescription_service.py` | `PrescriptionService` | `services/clinical-service/` | Rx drafting, item checks, atomic issuance. |
| `backend/shared/services/prescription_document_service.py` | `PrescriptionDocumentService` | `services/clinical-service/` | ReportLab PDF generator & SHA-256 checks. |
| `backend/shared/services/clinical_audit_service.py` | `ClinicalAuditService` | `services/clinical-service/` | Append-only event tracking. |
| `backend/fastapi_app/api/v1/consultations.py` | `/consultations/*` | `services/clinical-service/` | Clinical consultation REST API. |
| `backend/fastapi_app/api/v1/prescriptions.py` | `/prescriptions/*` | `services/clinical-service/` | Electronic prescription & PDF stream API. |
| **SUPPORTING CAPABILITIES (BACKGROUND MODULES / WORKERS)** | | | |
| `backend/django_app/apps/core/models.py` | `Notification` | Supporting Notification Module | Owned by notification engine; referenced to `users`. |
| `backend/shared/services/notification_service.py`| `NotificationService` | Supporting Notification Module | Deduplication, read receipts, event alerts. |
| `backend/fastapi_app/api/v1/notifications.py` | `/notifications/*` | Supporting Notification Module | In-app notification alerts REST API. |
| `backend/shared/services/report_service.py` | `ReportService` | Supporting Reporting Module (inside appointment-service) | Aggregations, daily trends, CSV/PDF exports. |
| `backend/fastapi_app/api/v1/reports.py` | `/reports/*` | Supporting Reporting Module (inside appointment-service) | Operational reporting REST API. |
| **SHARED LIBRARIES & COMMON INFRASTRUCTURE** | | | |
| `backend/shared/permissions/rbac.py` | `RoleEnum`, `has_role`, privacy checks | Shared Library (`mediconnect-common`) | RBAC rules packaged into common package for all 4 services. |
| `backend/shared/database/connection.py` | PyMySQL connection pool & health checks | Embedded in each service | Isolated connection management per microservice. |
| `backend/shared/utils/responses.py`, `validators.py` | Response envelopes & format validators | Shared Library (`mediconnect-common`) | Consistent API contracts. |
| `backend/fastapi_app/dependencies/auth.py` | `get_current_user`, `require_role` | Shared Library (`mediconnect-common`) | Pinned auth dependency across services. |
| `backend/fastapi_app/api/v1/health.py` | `/health`, `/health/ready` | Replicated in ALL Services | Standardized Kubernetes health probes. |

---

## 3. Frontend View Dependency Mapping (Django Views -> Internal REST APIs)

To migrate `mediconnect-frontend` cleanly without rewriting the UI or breaking user sessions, every Django web controller in `apps/accounts/views.py` and `apps/core/views.py` that currently makes direct in-process calls to `backend/shared/services/` will be refactored to call the corresponding backend microservice REST API via an internal HTTP client adapter:

```
+---------------------------------------------------------------------------------------------------------------------+
|                               FRONTEND VIEW TO INTERNAL REST API MAPPING MATRIX                                     |
+-----------------------------+------------------------------------+--------------------------+-----------------------+
| Frontend View Function      | Direct In-Process Service Call     | Target Microservice      | Target Internal API   |
+-----------------------------+------------------------------------+--------------------------+-----------------------+
| login_view                  | UserService.authenticate_credentials | identity-service         | POST /api/v1/auth/token|
| admin_login_view            | UserService.authenticate_credentials | identity-service         | POST /api/v1/auth/token|
| register_view               | UserService.register_patient_user  | identity-service         | POST /api/v1/auth/register|
|                             | ProfileService.get_or_create_pat...| patient-provider-service | POST /api/v1/patients |
| patient_dashboard_view      | ProfileService.get_or_create_pat...| patient-provider-service | GET /api/v1/patients/me|
|                             | DepartmentService.list_departments | patient-provider-service | GET /api/v1/departments|
|                             | AppointmentService.list_appoint... | appointment-service      | GET /api/v1/appointments|
|                             | PrescriptionService.list_prescr... | clinical-service         | GET /api/v1/prescriptions|
| patient_profile_view        | ProfileService.update_patient_prof.| patient-provider-service | PUT /api/v1/patients/me|
| patient_appointments_view   | AppointmentService.list_appoint... | appointment-service      | GET /api/v1/appointments|
| patient_book_appointment_view| DepartmentService.list_departments | patient-provider-service | GET /api/v1/departments|
|                             | ProfileService.search_doctors      | patient-provider-service | GET /api/v1/doctors   |
|                             | SchedulingService.generate_avail...| appointment-service      | GET /api/v1/doctors/{id}/available-slots|
|                             | AppointmentService.book_appointment| appointment-service      | POST /api/v1/appointments|
| patient_appointments_manage | AppointmentService.cancel_appoint..| appointment-service      | POST /api/v1/appointments/{id}/cancel|
|                             | AppointmentService.reschedule_app..| appointment-service      | POST /api/v1/appointments/{id}/reschedule|
| patient_history_view        | ConsultationService.get_patient... | clinical-service         | GET /api/v1/consultations|
| patient_consultation_detail | ConsultationService.get_consult... | clinical-service         | GET /api/v1/consultations/{id}|
| patient_prescriptions_view  | PrescriptionService.list_prescr... | clinical-service         | GET /api/v1/prescriptions|
| patient_prescription_down...| PrescriptionDocumentService.get... | clinical-service         | GET /api/v1/prescriptions/{id}/document|
| doctor_dashboard_view       | AppointmentService.list_appoint... | appointment-service      | GET /api/v1/appointments|
|                             | ProfileService.get_or_create_doc...| patient-provider-service | GET /api/v1/doctors/me |
| doctor_profile_view         | ProfileService.update_doctor_prof..| patient-provider-service | PUT /api/v1/doctors/me |
| doctor_schedule_view        | SchedulingService.get_doctor_sche..| appointment-service      | GET /api/v1/doctors/me/schedules|
|                             | SchedulingService.create_or_upd... | appointment-service      | POST /api/v1/doctors/me/schedules|
|                             | SchedulingService.get_doctor_breaks| appointment-service      | GET /api/v1/doctors/me/breaks|
|                             | SchedulingService.get_doctor_hol...| appointment-service      | GET /api/v1/doctors/me/holidays|
| doctor_consultation_work... | ConsultationService.start_consult..| clinical-service         | POST /api/v1/consultations/start|
|                             | ConsultationService.save_draft     | clinical-service         | PUT /api/v1/consultations/{id}/draft|
|                             | ConsultationService.complete_con...| clinical-service         | POST /api/v1/consultations/{id}/complete|
|                             | PrescriptionService.create_pres... | clinical-service         | POST /api/v1/prescriptions|
|                             | PrescriptionService.issue_prescr...| clinical-service         | POST /api/v1/prescriptions/{id}/issue|
| admin_dashboard_view        | ReportService.get_operational_kpis | appointment-service      | GET /api/v1/reports/kpis|
|                             | AppointmentService.get_appointm... | appointment-service      | GET /api/v1/admin/appointments/kpi|
| admin_departments_view      | DepartmentService.create_department| patient-provider-service | POST /api/v1/departments|
|                             | DepartmentService.update_department| patient-provider-service | PUT /api/v1/departments/{id}|
| admin_users_view            | UserService.list_users             | identity-service         | GET /api/v1/admin/users|
|                             | UserService.admin_create_user      | identity-service         | POST /api/v1/admin/users|
| admin_doctors_view          | ProfileService.admin_list_doctors  | patient-provider-service | GET /api/v1/admin/doctors|
|                             | ProfileService.admin_create_doctor | patient-provider-service | POST /api/v1/admin/doctors|
| admin_schedules_view        | SchedulingService.admin_list_sch...| appointment-service      | GET /api/v1/admin/schedules|
|                             | SchedulingService.get_schedule_k...| appointment-service      | GET /api/v1/admin/schedules/kpi|
| admin_appointments_view     | AppointmentService.admin_list_ap...| appointment-service      | GET /api/v1/admin/appointments|
| admin_reports_view          | ReportService.get_operational_kpis | appointment-service      | GET /api/v1/reports/kpis|
|                             | ReportService.get_daily_trend      | appointment-service      | GET /api/v1/reports/daily-trend|
| receptionist_dashboard_view | AppointmentService.list_appoint... | appointment-service      | GET /api/v1/appointments|
| receptionist_patients_view  | PatientService.list_patients       | patient-provider-service | GET /api/v1/patients   |
| notifications_list_view     | NotificationService.list_notifi... | Notification Module      | GET /api/v1/notifications|
+-----------------------------+------------------------------------+--------------------------+-----------------------+
```

---

## 4. Service Extraction Dependency Order

The extraction of microservices must execute in topological dependency order:

```
[1. identity-service] ──> [2. patient-provider-service] ──> [3. appointment-service] ──> [4. clinical-service]
        │                                                                                        │
        └─────────────────────────────── [5. mediconnect-frontend] ──────────────────────────────┘
                                                    │
                                     [6. Supporting Modules / Workers]
```

### Dependency Rationale:
1. **`identity-service` (First):** Establishes authentication contracts, password hashing, and user identity (`user_id`). All subsequent services require `user_id` to anchor domain profiles.
2. **`patient-provider-service` (Second):** Maps `user_id` to `PatientProfile`, `DoctorProfile`, and clinical taxonomy. Scheduling and bookings cannot exist without active doctor and patient entities.
3. **`appointment-service` (Third):** Depends on `DoctorProfile` and `PatientProfile` IDs to compute slot availability and execute concurrency-safe bookings.
4. **`clinical-service` (Fourth):** Consultations strictly require a confirmed `Appointment` record. Prescriptions require an active `Consultation`.
5. **`mediconnect-frontend` (Fifth):** Refactored once all four backend services are running independently and passing contract validation.
6. **Supporting Capabilities (Sixth):** Notification background workers and report export generators integrated across the verified service network.
