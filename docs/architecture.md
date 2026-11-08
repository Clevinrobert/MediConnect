# MediConnect System Architecture Specification

## 1. Executive Architectural Overview

MediConnect is an enterprise-grade digital healthcare platform engineered to streamline hospital appointments, doctor scheduling, electronic consultation notes, and telehealth sessions.

The system is designed with a **Separation of Concerns (SoC)** hybrid architecture:
- **Django**: Manages web UI workflows, server-side template rendering, session-based role authorization, Django Admin, and **authoritative database schema migrations**.
- **FastAPI**: Provides high-performance, asynchronous REST API endpoints for telehealth microservices, mobile apps, third-party hospital integrations, and Swagger/OpenAPI documentation.
- **Shared Domain Layer**: Eliminates code duplication by centralizing business logic, authentication algorithms, RBAC role matrices, database connections, and validation utilities.
- **MySQL 8 (InnoDB)**: Serves as the single unified relational persistence store.

```
                              +---------------------------------------+
                              |         End Users / Clients           |
                              |   Patients, Doctors, Administrators   |
                              +-------------------+-------------------+
                                                  |
                         +------------------------+------------------------+
                         |                                                 |
             [ Web Browser - HTTP ]                            [ REST API Clients - HTTP ]
                         |                                                 |
                         v                                                 v
           +---------------------------+                     +---------------------------+
           |     Django Web Portal     |                     |    FastAPI REST Engine    |
           |     (Port 8080/default)   |                     |       (Port 8000)         |
           |---------------------------|                     |---------------------------|
           | - Template Engine (HTML5) |                     | - Asynchronous Endpoints  |
           | - Session Authentication  |                     | - Pydantic DTO Validation |
           | - Admin Backoffice        |                     | - Swagger / OpenAPI Docs  |
           | - Single Schema Owner     |                     | - Health & Readiness API  |
           +-------------+-------------+                     +-------------+-------------+
                         |                                                 |
                         +------------------------+------------------------+
                                                  |
                                                  v
                               +-------------------------------------+
                               |        Shared Domain Module         |
                               |          (backend/shared)           |
                               |-------------------------------------|
                               | - AuthService (PBKDF2 / Tokens)     |
                               | - UserService (Profiles & Queries)  |
                               | - RBAC Permission Matrix            |
                               | - PyMySQL Connection & Health       |
                               | - Standard Response Envelopes       |
                               | - Unified Validators                |
                               +------------------+------------------+
                                                  |
                                                  v
                               +-------------------------------------+
                               |           MySQL 8 Database          |
                               |          Schema: mediconnect        |
                               |-------------------------------------|
                               | - users                             |
                               | - roles                             |
                               | - user_roles                        |
                               | - (Future hospital domain tables)   |
                               +-------------------------------------+
```

---

## 2. Frontend Architecture

- **Location**: `frontend/`
  - `frontend/templates/`: Central repository of HTML5 templates extending `base.html`.
  - `frontend/static/css/style.css`: Clean, accessible healthcare design system (medical blue `#0284c7`, neutral surfaces, responsive breakpoints).
  - `frontend/static/js/main.js`: Mobile hamburger menu toggle, auto-dismissible alert notifications, and client accessibility enhancements.
- **Templating**: Django template engine with discovery configured at `PROJECT_ROOT / 'frontend' / 'templates'`.
- **Role-Aware Dashboards**:
  - `/patient/dashboard/`: Tailored for registered patients.
  - `/doctor/dashboard/`: Tailored for verified healthcare providers.
  - `/admin/dashboard/`: Central administration hub.

---

## 3. Django Web Application Responsibilities

- **Web Routing & Views**: Handles login (`/login/`), registration (`/register/`), logout (`/logout/`), and dashboard views.
- **Authentication**: Native PBKDF2-SHA256 password hashing, CSRF token validation, session storage, and cookie protection.
- **Django Administration**: Accessible at `/django-admin/` for superusers and hospital operational staff.
- **Authoritative Schema Ownership**: Django ORM generates and applies all migrations (`python manage.py makemigrations` and `python manage.py migrate`). No third-party migration tools are permitted.

---

## 4. FastAPI REST Layer Responsibilities

- **High-Throughput REST APIs**: Asynchronous endpoints rooted at `/api/v1`.
- **Documentation**: Automatic OpenAPI 3.1 specification at `/openapi.json` and interactive Swagger UI at `/docs`.
- **Probes**:
  - `GET /api/v1/health`: Liveness probe for uptime monitoring.
  - `GET /api/v1/health/ready`: Readiness probe actively testing MySQL connectivity.
- **Identity Contract**:
  - `GET /api/v1/auth/me`: Verifies incoming `Authorization: Bearer <token>` and returns user identity with assigned roles.
  - `POST /api/v1/auth/token`: Exchanges credentials for a signed token.

---

## 5. Shared Service Layer (`backend/shared`)

Both Django and FastAPI depend on this shared layer:
1. `services/auth_service.py`: Centralized password hashing, signature verification, and token lifecycle.
2. `services/user_service.py`: Standard user lookup and authentication queries.
3. `services/department_service.py`: Clinical departments and medical specialities taxonomy.
4. `services/profile_service.py`: Patient demographics, doctor qualifications/fees, and receptionist profiles.
5. `services/scheduling_service.py`: Weekly working shifts, scheduled breaks, holidays, unavailable periods, and dynamic slot generation engine.
6. `services/appointment_service.py`: Atomic booking engine, row-level locking concurrency protection, rescheduling, and cancellations.
7. `permissions/rbac.py`: Canonical `RoleEnum` (`PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`) and authorization evaluators (`has_role`, `require_role`, `can_access_clinical_data`).
8. `database/connection.py`: MySQL connection manager, health check ping, and configuration loader.
9. `utils/responses.py`: Standardized success and error envelope models.
10. `utils/validators.py`: Common validation logic for email addresses, usernames, passwords, and phone numbers.

---

## 6. Appointment Lifecycle & Concurrency Architecture

### A. Lifecycle State Machine
```
   [ AVAILABLE SLOT ]
           │
           │ (Atomic Booking with select_for_update)
           ▼
     [ CONFIRMED ] ─────────────────────────┐
           │                                │
     ┌─────┴──────────────┐                 │ (Cancelled by Patient/Staff)
     ▼                    ▼                 ▼
[ COMPLETED ]        [ NO_SHOW ]       [ CANCELLED ]
                                            │
                                            ▼
                                  (Slot Released to Pool)
```

### B. Concurrency & Double-Booking Prevention Strategy
- **Transaction Isolation**: Encapsulated within Django's `transaction.atomic()` ensuring strict ACID guarantees.
- **Row-Level Serialization**: Executes `DoctorProfile.objects.select_for_update()` to serialize concurrent slot requests for the target doctor.
- **Overlapping Check**: Executes `Appointment.objects.select_for_update().filter(doctor_id=..., appointment_date=..., status__in=['CONFIRMED', 'PENDING'], start_time__lt=end_time, end_time__gt=start_time)` inside the transaction.
- **Conflict Handling**: Competing transactions detect overlapping active bookings and raise an explicit `AppointmentConflictError`, returning an HTTP 409 Conflict response.
- **Immediate Slot Release**: When an appointment is marked `CANCELLED`, it is excluded from active conflicts, immediately restoring the slot to the available slot pool.


