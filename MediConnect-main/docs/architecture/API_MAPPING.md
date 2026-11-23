# MediConnect — API & Route Mapping Specification

**Document ID:** MEDICONNECT-ARCH-005  
**Revision:** 2.0 (Post-Audit Review & Corrections)  
**Phase:** Phase 1 — Architecture Specification & Refinements  
**Status:** Approved in Principle / Pending Final Review  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Overview

This document provides a comprehensive inventory of all **REST API endpoints** and **Django Web UI routes** in the MediConnect platform, mapping each to its authoritative destination microservice and specifying the API Gateway / Ingress routing configuration.

---

## 2. Ingress & API Gateway Path Routing Matrix

The Kubernetes Ingress controller (e.g. NGINX Ingress or Azure Application Gateway Ingress Controller - AGIC) routes external traffic to the appropriate service based on URL path prefixes:

```
+-----------------------------------------------------------------------------------------------------------------+
|                                    INGRESS / API GATEWAY PATH ROUTING MATRIX                                    |
+------------------------------------+-----------------------------+-----------------------+----------------------+
| External URL Path Pattern          | Target Microservice         | ClusterIP Service     | Target Container Port|
+------------------------------------+-----------------------------+-----------------------+----------------------+
| /api/v1/health*                    | Routed to specific or all   | (All Services)        | 8001 / 8002 / 8003   |
| /api/v1/auth/*                     | identity-service            | identity-svc          | 8001                 |
| /api/v1/admin/users*               | identity-service            | identity-svc          | 8001                 |
| /api/v1/departments*               | patient-provider-service    | patient-provider-svc  | 8002                 |
| /api/v1/doctors*                   | patient-provider-service    | patient-provider-svc  | 8002                 |
| /api/v1/patients*                  | patient-provider-service    | patient-provider-svc  | 8002                 |
| /api/v1/admin/doctors*             | patient-provider-service    | patient-provider-svc  | 8002                 |
| /api/v1/notifications*             | Supporting Notification Mod.| patient-provider-svc  | 8002                 |
| /api/v1/doctors/me/schedules*      | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/doctors/me/breaks*         | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/doctors/me/holidays*       | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/doctors/me/unavailable*    | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/doctors/{id}/available*    | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/appointments*              | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/admin/schedules*           | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/admin/appointments*        | appointment-service         | appointment-svc       | 8003                 |
| /api/v1/reports*                   | Supporting Reporting Module | appointment-svc       | 8003                 |
| /api/v1/consultations*             | clinical-service            | clinical-svc          | 8004                 |
| /api/v1/prescriptions*             | clinical-service            | clinical-svc          | 8004                 |
| /* (All HTML Portal Pages)         | mediconnect-frontend        | frontend-svc          | 8080                 |
+------------------------------------+-----------------------------+-----------------------+----------------------+
```

---

## 3. Comprehensive REST API Endpoints Inventory

### 3.1. `identity-service` Endpoints (Port 8001)

| HTTP Method | Endpoint URI | Target Function | RBAC / Auth Required | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | `health_check` | Public | Liveness probe returning service status |
| `GET` | `/health/ready` | `readiness_check` | Public | Readiness probe checking MySQL connectivity |
| `POST` | `/api/v1/auth/token` | `login_for_access_token` | Public | Authenticates credentials and returns signed Bearer token |
| `GET` | `/api/v1/auth/me` | `get_my_profile` | Authenticated (Any role) | Returns current authenticated user profile and roles |
| `GET` | `/api/v1/admin/users` | `list_admin_users` | `ADMIN` | Lists system users with filtering and pagination |
| `GET` | `/api/v1/admin/users/{id}` | `get_admin_user` | `ADMIN` | Retrieves details for a specific user |
| `POST` | `/api/v1/admin/users` | `create_admin_user` | `ADMIN` | Provisions a new user account with specified roles |
| `PUT` | `/api/v1/admin/users/{id}` | `update_admin_user` | `ADMIN` | Updates username, email, phone, roles |
| `PATCH` | `/api/v1/admin/users/{id}/status` | `set_user_status` | `ADMIN` | Activates or deactivates a user (self-deactivation guarded) |

### 3.2. `patient-provider-service` Endpoints (Port 8002)

| HTTP Method | Endpoint URI | Target Function | RBAC / Auth Required | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health`, `/health/ready` | Probes | Public | Liveness and readiness checks |
| `GET` | `/api/v1/departments` | `list_departments` | Public / Any | Lists hospital clinical departments |
| `POST` | `/api/v1/departments` | `create_department` | `ADMIN` | Creates a new clinical department |
| `GET` | `/api/v1/departments/{id}` | `get_department` | Public / Any | Retrieves department details with active specialities |
| `PUT` | `/api/v1/departments/{id}` | `update_department` | `ADMIN` | Updates department metadata |
| `PATCH` | `/api/v1/departments/{id}/status`| `set_department_status` | `ADMIN` | Toggles department active status |
| `POST` | `/api/v1/departments/{id}/specialities` | `create_speciality` | `ADMIN` | Adds a medical speciality to a department |
| `PUT` | `/api/v1/departments/{id}/specialities/{s_id}` | `update_speciality` | `ADMIN` | Updates a medical speciality |
| `PATCH`| `/api/v1/departments/{id}/specialities/{s_id}/status` | `set_speciality_status` | `ADMIN` | Toggles speciality active status |
| `POST` | `/api/v1/departments/assign-doctor` | `assign_doctor_department` | `ADMIN` | Assigns a doctor to a department |
| `POST` | `/api/v1/departments/assign-doctor-specialities` | `assign_doctor_specialities` | `ADMIN` | Assigns doctor specialities |
| `GET` | `/api/v1/doctors` | `search_doctors` | Public / Any | Searches active doctors by dept, spec, telehealth |
| `GET` | `/api/v1/doctors/me` | `get_my_doctor_profile`| `DOCTOR` | Retrieves authenticated doctor profile |
| `PUT` | `/api/v1/doctors/me` | `update_my_doctor_profile` | `DOCTOR` | Updates qualifications, bio, fees, telehealth |
| `GET` | `/api/v1/doctors/{id}` | `get_doctor_by_id` | Public / Any | Retrieves public doctor profile |
| `GET` | `/api/v1/patients/me` | `get_my_patient_profile` | `PATIENT` | Retrieves authenticated patient medical summary |
| `PUT` | `/api/v1/patients/me` | `update_my_patient_profile` | `PATIENT` | Updates patient demographics and emergency contact |
| `GET` | `/api/v1/patients` | `list_patients` | `ADMIN`, `RECEPTIONIST`, `DOCTOR` | Paginated patient search |
| `POST` | `/api/v1/patients` | `register_patient` | `ADMIN`, `RECEPTIONIST` | Registers new hospital patient |
| `GET` | `/api/v1/patients/{id}` | `get_patient_by_id` | `ADMIN`, `RECEPTIONIST`, `DOCTOR` | Retrieves patient details |
| `PUT` | `/api/v1/patients/{id}` | `admin_update_patient` | `ADMIN`, `RECEPTIONIST` | Updates patient details |
| `GET` | `/api/v1/admin/doctors` | `list_admin_doctors` | `ADMIN` | Administrative doctor list |
| `GET` | `/api/v1/admin/doctors/{id}` | `get_admin_doctor` | `ADMIN` | Administrative doctor details |
| `POST` | `/api/v1/admin/doctors` | `create_admin_doctor` | `ADMIN` | Provisions doctor account atomically |
| `PUT` | `/api/v1/admin/doctors/{id}` | `update_admin_doctor` | `ADMIN` | Updates doctor credentials & affiliation |
| `PATCH`| `/api/v1/admin/doctors/{id}/status` | `set_doctor_status` | `ADMIN` | Toggles doctor active status |

### 3.3. `appointment-service` Endpoints (Port 8003)

| HTTP Method | Endpoint URI | Target Function | RBAC / Auth Required | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health`, `/health/ready` | Probes | Public | Liveness and readiness checks |
| `GET` | `/api/v1/doctors/me/schedules` | `get_my_schedules` | `DOCTOR` | Retrieves doctor working shifts |
| `POST` | `/api/v1/doctors/me/schedules` | `create_my_schedule` | `DOCTOR` | Adds weekly working shift |
| `DELETE`| `/api/v1/doctors/me/schedules/{id}` | `delete_my_schedule` | `DOCTOR` | Deletes a working shift |
| `GET` | `/api/v1/doctors/me/breaks` | `get_my_breaks` | `DOCTOR` | Retrieves doctor breaks |
| `POST` | `/api/v1/doctors/me/breaks` | `create_my_break` | `DOCTOR` | Adds doctor break |
| `DELETE`| `/api/v1/doctors/me/breaks/{id}` | `delete_my_break` | `DOCTOR` | Deletes a break |
| `GET` | `/api/v1/doctors/me/holidays` | `get_my_holidays` | `DOCTOR` | Retrieves doctor holidays |
| `POST` | `/api/v1/doctors/me/holidays` | `create_my_holiday` | `DOCTOR` | Declares doctor holiday |
| `DELETE`| `/api/v1/doctors/me/holidays/{id}` | `delete_my_holiday` | `DOCTOR` | Deletes a holiday |
| `GET` | `/api/v1/doctors/me/unavailable` | `get_my_unavailable_periods` | `DOCTOR` | Retrieves doctor unavailable blocks |
| `POST` | `/api/v1/doctors/me/unavailable` | `create_my_unavailable_period`| `DOCTOR` | Adds unavailable block |
| `DELETE`| `/api/v1/doctors/me/unavailable/{id}` | `delete_my_unavailable_period` | `DOCTOR` | Deletes unavailable block |
| `GET` | `/api/v1/doctors/{id}/available-slots` | `get_doctor_available_slots` | Public / Any | Computes real-time bookable slots |
| `POST` | `/api/v1/appointments` | `book_appointment` | `PATIENT`, `RECEPTIONIST`, `ADMIN` | **Atomic booking with row-level locking** |
| `GET` | `/api/v1/appointments` | `list_appointments` | Authenticated (Role-filtered) | Lists user-visible appointments |
| `GET` | `/api/v1/appointments/{id}` | `get_appointment_detail` | Authenticated (Participant/Staff) | Retrieves appointment details |
| `POST` | `/api/v1/appointments/{id}/reschedule` | `reschedule_appointment` | Authenticated (Participant/Staff) | Reschedules appointment with slot lock |
| `POST` | `/api/v1/appointments/{id}/cancel` | `cancel_appointment` | Authenticated (Participant/Staff) | Cancels appointment |
| `GET` | `/api/v1/admin/schedules/kpi` | `get_schedule_kpi` | `ADMIN` | Capacity KPI summary |
| `GET` | `/api/v1/admin/schedules` | `list_admin_schedules` | `ADMIN` | Lists all doctor schedules |
| `POST` | `/api/v1/admin/schedules` | `create_admin_schedule` | `ADMIN` | Admin creates doctor schedule |
| `PUT` | `/api/v1/admin/schedules/{id}` | `update_admin_schedule` | `ADMIN` | Admin updates doctor schedule |
| `DELETE`| `/api/v1/admin/schedules/{id}` | `delete_admin_schedule` | `ADMIN` | Admin deletes schedule |
| `GET` | `/api/v1/admin/appointments/kpi` | `get_admin_appointment_kpi` | `ADMIN` | Master appointment metrics KPI |
| `GET` | `/api/v1/admin/appointments` | `list_admin_appointments` | `ADMIN` | Paginated hospital-wide appointments |
| `GET` | `/api/v1/admin/appointments/{id}` | `get_admin_appointment_detail` | `ADMIN` | Appointment details (clinical notes masked) |
| `POST` | `/api/v1/admin/appointments/{id}/reschedule` | `admin_reschedule` | `ADMIN` | Admin reschedules appointment |
| `POST` | `/api/v1/admin/appointments/{id}/cancel` | `admin_cancel` | `ADMIN` | Admin cancels appointment |
| `PATCH`| `/api/v1/admin/appointments/{id}/status` | `admin_update_status` | `ADMIN` | Admin updates status state machine |

### 3.4. `clinical-service` Endpoints (Port 8004)

| HTTP Method | Endpoint URI | Target Function | RBAC / Auth Required | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health`, `/health/ready` | Probes | Public | Liveness and readiness checks |
| `POST` | `/api/v1/consultations/start` | `start_consultation` | `DOCTOR` (Assigned only) | Starts clinical consultation (idempotent) |
| `GET` | `/api/v1/consultations/{id}` | `get_consultation` | Treating Doctor / Patient | Retrieves consultation notes & diagnosis |
| `PUT` | `/api/v1/consultations/{id}/draft` | `save_consultation_draft` | `DOCTOR` (Assigned only) | Saves in-progress clinical documentation |
| `POST` | `/api/v1/consultations/{id}/complete` | `complete_consultation` | `DOCTOR` (Assigned only) | Completes encounter (locks notes to read-only) |
| `POST` | `/api/v1/consultations/{id}/amendments` | `add_amendment` | `DOCTOR` (Assigned only) | Non-destructive post-completion addendum |
| `GET` | `/api/v1/prescriptions` | `list_prescriptions` | Patient owner / Treating Doctor | Lists authorized prescriptions |
| `POST` | `/api/v1/prescriptions` | `create_prescription_draft` | `DOCTOR` (Assigned only) | Creates draft electronic prescription |
| `GET` | `/api/v1/prescriptions/{id}` | `get_prescription` | Patient owner / Treating Doctor | Retrieves prescription & drug items |
| `PUT` | `/api/v1/prescriptions/{id}` | `update_prescription_draft` | `DOCTOR` (Assigned only) | Updates draft prescription |
| `POST` | `/api/v1/prescriptions/{id}/issue` | `issue_prescription` | `DOCTOR` (Assigned only) | **Issues prescription (immutable, triggers PDF)** |
| `POST` | `/api/v1/prescriptions/{id}/cancel`| `cancel_prescription` | `DOCTOR` (Assigned only) | Cancels prescription with audit reason |
| `GET` | `/api/v1/prescriptions/{id}/document` | `download_prescription_pdf` | Patient owner / Treating Doctor | Streams verified PDF with SHA-256 check |

### 3.5. Supporting Capabilities Endpoints (Notifications & Reports)

| HTTP Method | Endpoint URI | Target Function | RBAC / Auth Required | Owning Background Module |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/notifications` | `list_my_notifications` | Authenticated | Supporting Notification Module |
| `GET` | `/api/v1/notifications/unread-count` | `get_unread_count` | Authenticated | Supporting Notification Module |
| `POST` | `/api/v1/notifications/{id}/read` | `mark_notification_read` | Authenticated | Supporting Notification Module |
| `POST` | `/api/v1/notifications/read-all` | `mark_all_notifications_read` | Authenticated | Supporting Notification Module |
| `GET` | `/api/v1/reports/kpis` | `get_operational_kpis` | `ADMIN` | Supporting Reporting Module |
| `GET` | `/api/v1/reports/daily-trend` | `get_daily_trend` | `ADMIN` | Supporting Reporting Module |
| `GET` | `/api/v1/reports/departments` | `get_department_performance` | `ADMIN` | Supporting Reporting Module |
| `GET` | `/api/v1/reports/doctors` | `get_doctor_workload` | `ADMIN` | Supporting Reporting Module |
| `GET` | `/api/v1/reports/export/csv` | `export_csv` | `ADMIN` | Supporting Reporting Module |

---

## 4. Frontend Web View Dependency Mapping (`mediconnect-frontend`)

Every Django web controller in `apps/accounts/views.py` and `apps/core/views.py` is mapped to its target internal REST API endpoint:

```
+-----------------------------------------------------------------------------------------------------------------------------+
|                                  DJANGO FRONTEND VIEW TO INTERNAL REST API MAPPING                                          |
+----------------------------------+----------------------------------+--------------------------+----------------------------+
| Django Web View Function         | Existing Direct Service Call     | Target Microservice      | Target Internal API        |
+----------------------------------+----------------------------------+--------------------------+----------------------------+
| login_view                       | UserService.authenticate_creds   | identity-service         | POST /api/v1/auth/token    |
| admin_login_view                 | UserService.authenticate_creds   | identity-service         | POST /api/v1/auth/token    |
| register_view                    | UserService.register_patient_user| identity-service         | POST /api/v1/auth/register |
|                                  | ProfileService.get_or_create_pat.| patient-provider-service | POST /api/v1/patients      |
| patient_dashboard_view           | ProfileService.get_or_create_pat.| patient-provider-service | GET /api/v1/patients/me    |
|                                  | DepartmentService.list_depts     | patient-provider-service | GET /api/v1/departments    |
|                                  | AppointmentService.list_apts     | appointment-service      | GET /api/v1/appointments   |
|                                  | PrescriptionService.list_rx      | clinical-service         | GET /api/v1/prescriptions  |
| patient_profile_view             | ProfileService.update_patient_p..| patient-provider-service | PUT /api/v1/patients/me    |
| patient_appointments_view        | AppointmentService.list_apts     | appointment-service      | GET /api/v1/appointments   |
| patient_book_appointment_view    | DepartmentService.list_depts     | patient-provider-service | GET /api/v1/departments    |
|                                  | ProfileService.search_doctors    | patient-provider-service | GET /api/v1/doctors        |
|                                  | SchedulingService.generate_slots | appointment-service      | GET /api/v1/doctors/{id}/..|
|                                  | AppointmentService.book_appoint..| appointment-service      | POST /api/v1/appointments  |
| patient_appointments_manage_view | AppointmentService.cancel_appoint| appointment-service      | POST /api/v1/appointments/.|
|                                  | AppointmentService.reschedule_apt| appointment-service      | POST /api/v1/appointments/.|
| patient_history_view             | ConsultationService.get_history  | clinical-service         | GET /api/v1/consultations  |
| patient_consultation_detail_view | ConsultationService.get_consult..| clinical-service         | GET /api/v1/consultations/.|
| patient_prescriptions_view       | PrescriptionService.list_rx      | clinical-service         | GET /api/v1/prescriptions  |
| patient_prescription_download_v..| PrescriptionDocumentService.get..| clinical-service         | GET /api/v1/prescriptions/.|
| doctor_dashboard_view            | AppointmentService.list_apts     | appointment-service      | GET /api/v1/appointments   |
|                                  | ProfileService.get_or_create_doc.| patient-provider-service | GET /api/v1/doctors/me     |
| doctor_profile_view              | ProfileService.update_doctor_p.. | patient-provider-service | PUT /api/v1/doctors/me     |
| doctor_schedule_view             | SchedulingService.get_schedules  | appointment-service      | GET /api/v1/doctors/me/sch.|
|                                  | SchedulingService.create_schedule| appointment-service      | POST /api/v1/doctors/me/sc.|
|                                  | SchedulingService.get_breaks     | appointment-service      | GET /api/v1/doctors/me/brk.|
|                                  | SchedulingService.get_holidays   | appointment-service      | GET /api/v1/doctors/me/hol.|
| doctor_consultation_workspace_v..| ConsultationService.start_consult| clinical-service         | POST /api/v1/consultations/|
|                                  | ConsultationService.save_draft   | clinical-service         | PUT /api/v1/consultations/.|
|                                  | ConsultationService.complete_con.| clinical-service         | POST /api/v1/consultations/|
|                                  | PrescriptionService.create_draft | clinical-service         | POST /api/v1/prescriptions |
|                                  | PrescriptionService.issue_rx     | clinical-service         | POST /api/v1/prescriptions/|
| admin_dashboard_view             | ReportService.get_kpis           | appointment-service      | GET /api/v1/reports/kpis   |
|                                  | AppointmentService.get_kpi_sum.. | appointment-service      | GET /api/v1/admin/appoint..|
| admin_departments_view           | DepartmentService.create_dept    | patient-provider-service | POST /api/v1/departments   |
|                                  | DepartmentService.update_dept    | patient-provider-service | PUT /api/v1/departments/{id|
| admin_users_view                 | UserService.list_users           | identity-service         | GET /api/v1/admin/users    |
|                                  | UserService.admin_create_user    | identity-service         | POST /api/v1/admin/users   |
| admin_doctors_view               | ProfileService.admin_list_doctors| patient-provider-service | GET /api/v1/admin/doctors  |
|                                  | ProfileService.admin_create_doc  | patient-provider-service | POST /api/v1/admin/doctors |
| admin_schedules_view             | SchedulingService.admin_list_sch.| appointment-service      | GET /api/v1/admin/schedules|
| admin_appointments_view          | AppointmentService.admin_list_ap.| appointment-service      | GET /api/v1/admin/appoint..|
| admin_reports_view               | ReportService.get_kpis           | appointment-service      | GET /api/v1/reports/kpis   |
| receptionist_dashboard_view      | AppointmentService.list_apts     | appointment-service      | GET /api/v1/appointments   |
| receptionist_patients_view       | PatientService.list_patients     | patient-provider-service | GET /api/v1/patients       |
| notifications_list_view          | NotificationService.list_notif.. | Notification Module      | GET /api/v1/notifications  |
+----------------------------------+----------------------------------+--------------------------+----------------------------+
```
