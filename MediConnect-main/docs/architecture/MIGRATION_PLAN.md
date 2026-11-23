# MediConnect — Phased Migration & Implementation Plan

**Document ID:** MEDICONNECT-ARCH-006  
**Revision:** 2.0 (Post-Audit Review & Corrections)  
**Phase:** Phase 1 — Architecture Specification & Refinements  
**Status:** Approved in Principle / Pending Final Review  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Migration Strategy & Governance

This migration plan outlines the exact, risk-mitigated path to transform the existing MediConnect monolith into a production-ready, **four-microservice + Django frontend** platform hosted on **Microsoft Azure Kubernetes Service (AKS)**.

### Strict Governance Rules
1. **Work Phase by Phase:** Each phase must be verified and signed off before proceeding to the next.
2. **Explicit Approval Gate:** No repository restructuring or service extraction may begin until the user reviews and explicitly authorizes Phase 2.
3. **Preserve Database & Schema:** Single MySQL 8.4 database (`mediconnect`) and existing Django migrations (`0001` through `0007`) are preserved. Zero tables or foreign keys are dropped.
4. **Implement One Microservice at a Time:** Extract, test, and containerize each microservice in isolation in topological dependency order.
5. **No Blind Deployments:** Azure infrastructure (Terraform) and Kubernetes manifests (Helm) are fully prepared as code, but will not be provisioned without explicit approval.

---

## 2. Service Extraction Dependency Order

The extraction of microservices must follow a strict topological order based on domain dependency hierarchy:

```
[Step 1: identity-service]
       │
       ▼ (Provides User IDs & Auth Tokens)
[Step 2: patient-provider-service]
       │
       ▼ (Provides Active Doctor & Patient Profiles)
[Step 3: appointment-service]
       │
       ▼ (Provides Confirmed Appointment IDs)
[Step 4: clinical-service]
       │
       ▼ (Backend Services 1–4 Validated via Automated Tests)
[Step 5: mediconnect-frontend] (Refactored to Call REST APIs via Internal Adapter)
       │
       ▼
[Step 6: Supporting Modules & Azure Blob Storage Integration]
```

### Dependency Rationale:
1. **`identity-service` (First):** Foundational service. All other microservices require user identity (`user_id`), role normalization (`RoleEnum`), and token validation contracts.
2. **`patient-provider-service` (Second):** Maps `user_id` to `PatientProfile`, `DoctorProfile`, and clinical taxonomy (`departments`, `specialities`). Doctor and patient entities are prerequisite for bookings.
3. **`appointment-service` (Third):** Depends on `DoctorProfile` and `PatientProfile` IDs to compute slot availability and execute concurrency-safe bookings.
4. **`clinical-service` (Fourth):** Consultations strictly require a confirmed `Appointment` record. Prescriptions require an active `Consultation`.
5. **`mediconnect-frontend` (Fifth):** Once backend microservice REST endpoints are verified with automated unit tests, frontend views are refactored from direct Python service calls to HTTP client API calls.
6. **Supporting Capabilities (Sixth):** Notification background workers and report export generators integrated across the verified service network.

---

## 3. Comprehensive Risk Register

| Risk ID | Risk Description | Likelihood | Impact | Mitigation Strategy | Contingency Plan |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **RSK-01** | **Appointment Double-Booking Regression** during service extraction | Low | High | Keep all booking, shifts, breaks, holidays, and row-locking logic in `appointment-service`. Run concurrent booking stress tests (50 concurrent threads) before approval. | Rollback to monolithic booking logic; maintain single transaction boundary. |
| **RSK-02** | **Session Invalidation** during frontend extraction | Medium | High | Retain Django session cookies and HMAC token signing algorithms unchanged. Shared auth validator deployed across all 4 services. | Retain monolithic session backend in Django frontend until token migration is verified. |
| **RSK-03** | **Cascading Service Latency** from synchronous inter-service REST calls | Medium | Medium | Implement strict 3-second HTTP timeouts, connection pooling, and circuit breaking via Tenacity/httpx. | Cache non-sensitive taxonomy and doctor profile metadata in-memory for 5 minutes. |
| **RSK-04** | **Clinical Data Leakage** in application logs | Low | Critical | Implement automated structured logging filter that redacts sensitive clinical fields (`notes`, `diagnosis`, `medications`). | Periodic automated log scans and audit log verification. |
| **RSK-05** | **Prescription PDF Checksum Mismatch** during Azure Blob Storage migration | Low | High | Pre-migration script verifies SHA-256 of all files in `storage/prescriptions/` against `prescription_documents`. | Dual-storage fallback: check Azure Blob Storage first, fall back to local disk if blob is missing. |
| **RSK-06** | **Database Lock Contention** on `DoctorProfile` during peak booking hours | Low | Medium | Lock duration is minimized (under 15ms) by keeping all non-database validation outside the transaction and executing only fast index queries inside. | Optimize MySQL InnoDB buffer pool and transaction isolation settings. |

---

## 4. Phased Implementation Roadmap

### Phase 1: Repository Audit & Documentation Refinement (COMPLETED)
- Inspect all Django models, FastAPI routes, shared domain services, templates, database scripts, and tests.
- Produce revised architectural specifications incorporating review feedback:
  - `docs/architecture/EXISTING_ARCHITECTURE.md`
  - `docs/architecture/TARGET_ARCHITECTURE.md` (Rev 2.0)
  - `docs/architecture/SERVICE_MAPPING.md` (Rev 2.0)
  - `docs/architecture/DATABASE_OWNERSHIP.md` (Rev 2.0)
  - `docs/architecture/API_MAPPING.md` (Rev 2.0)
  - `docs/architecture/MIGRATION_PLAN.md` (Rev 2.0)
- **Status:** Complete. Zero code or schema modifications made.

---

### Phase 2: Architecture Review & Approval Gate (CURRENT STOPPING POINT)
- Present the revised architecture, risk register, and dependency order to the user.
- **AWAIT EXPLICIT USER APPROVAL** before executing repository restructuring or creating service code.

---

### Phase 3: Repository Restructuring & Incremental Service Extraction
*To be executed only upon explicit user approval:*

#### Step 3.1: Service 1 — `identity-service`
1. Create `services/identity-service/` directory structure.
2. Extract `User`, `Role`, `UserRole` models and `AuthService`, `UserService`.
3. Implement independent FastAPI entry point on port 8001 with `/api/v1/auth/*` and `/api/v1/admin/users/*`.
4. Implement `/health` and `/health/ready` probes.
5. Create independent `Dockerfile` and `requirements.txt`.
6. Run isolated unit tests for authentication, PBKDF2 hashing, and user lifecycle.

#### Step 3.2: Service 2 — `patient-provider-service`
1. Create `services/patient-provider-service/` directory structure.
2. Extract `Department`, `Speciality`, `PatientProfile`, `DoctorProfile`, `DoctorSpeciality`, `ReceptionistProfile`, `AdminProfile`.
3. Extract `DepartmentService`, `ProfileService`, `PatientService`.
4. Implement FastAPI entry point on port 8002 with `/api/v1/departments/*`, `/api/v1/doctors/*`, `/api/v1/patients/*`, `/api/v1/admin/doctors/*`.
5. Implement health probes, independent `Dockerfile`, and `requirements.txt`.
6. Run isolated unit tests for taxonomy and doctor directory.

#### Step 3.3: Service 3 — `appointment-service`
1. Create `services/appointment-service/` directory structure.
2. Extract `DoctorSchedule`, `DoctorBreak`, `DoctorHoliday`, `DoctorUnavailablePeriod`, `Appointment`.
3. Extract `SchedulingService`, `AppointmentService`, `ReportService`.
4. **Preserve pessimistic row-level locking (`select_for_update()`) on DoctorProfile row and atomic booking transaction boundary**.
5. Implement FastAPI entry point on port 8003 with `/api/v1/schedules/*`, `/api/v1/availability/*`, `/api/v1/appointments/*`, `/api/v1/admin/schedules/*`, `/api/v1/admin/appointments/*`, `/api/v1/reports/*`.
6. Implement health probes, independent `Dockerfile`, and `requirements.txt`.
7. Run concurrency stress tests verifying zero double bookings.

#### Step 3.4: Service 4 — `clinical-service`
1. Create `services/clinical-service/` directory structure.
2. Extract `Consultation`, `ConsultationAmendment`, `Prescription`, `PrescriptionItem`, `PrescriptionDocument`, `ClinicalAuditLog`.
3. Extract `ConsultationService`, `PrescriptionService`, `PrescriptionDocumentService`, `ClinicalAuditService`.
4. Maintain MySQL triggers `trg_clinical_audit_no_update` and `trg_clinical_audit_no_delete`.
5. Implement FastAPI entry point on port 8004 with `/api/v1/consultations/*` and `/api/v1/prescriptions/*`.
6. Implement health probes, independent `Dockerfile`, and `requirements.txt`.
7. Run clinical unit tests verifying immutable prescriptions, append-only audit logs, and SHA-256 PDF checksums.

#### Step 3.5: `mediconnect-frontend`
1. Refactor Django web views in `frontend/` to invoke backend microservice REST APIs via an internal HTTP client adapter (`httpx` with connection pooling).
2. Maintain Django session authentication and CSRF token handling.
3. Preserve all existing templates (`frontend/templates/**`), CSS styles (`style.css`), and JavaScript behaviors (`main.js`).
4. Create independent `Dockerfile` and `requirements.txt`.
5. Verify all user dashboards (Patient, Doctor, Admin, Receptionist) render identically.

#### Step 3.6: Supporting Capabilities Integration (Notifications & Reporting)
1. Implement the Supporting Notification Module / Worker owning `notifications` table and processing alerts.
2. Wire up appointment and clinical lifecycle event triggers to notifications.
3. Verify unread badge count updates dynamically.

---

### Phase 4: Local Docker Compose Environment & Integration Testing
- Configure root `docker-compose.yml`:
  - `mysql`: MySQL 8.4 container with `init.sql`.
  - `identity-service`: port 8001
  - `patient-provider-service`: port 8002
  - `appointment-service`: port 8003
  - `clinical-service`: port 8004
  - `mediconnect-frontend`: port 8080
- Execute automated integration tests across all 5 containers:
  1. User registration & login -> token issuance.
  2. Patient profile & doctor directory query.
  3. Concurrent slot booking test (double-booking prevention verification).
  4. Consultation initiation, completion, and amendment.
  5. Prescription issuance and PDF download with SHA-256 verification.
  6. Clinical audit trail recording.
  7. In-app notification creation and read receipts.
  8. Operational KPI report aggregation and CSV download.

---

### Phase 5: Azure Infrastructure as Code (Terraform)
We select **Terraform** as the declarative IaC tool for multi-environment Azure provisioning.

```
infrastructure/terraform/
├── environments/
│   ├── dev/
│   ├── staging/
│   └── prod/
├── modules/
│   ├── resource_group/
│   ├── vnet/
│   ├── aks/
│   ├── mysql_flexible/
│   ├── blob_storage/
│   ├── key_vault/
│   ├── acr/
│   ├── monitor/
│   └── service_bus/
```

---

### Phase 6: Kubernetes Manifests & Helm Charts
Create modular Helm chart `infrastructure/helm/mediconnect` with subcharts or parameterized templates for the 4 services and frontend:
- Non-root containers (UID 10001).
- Resource requests and limits.
- Liveness and readiness probes.
- Azure Workload Identity and Key Vault CSI driver integration.
- NetworkPolicies and Horizontal Pod Autoscalers (HPA).

---

### Phase 7: Azure DevOps CI/CD Pipeline
Define multi-stage Azure DevOps Pipeline in `azure-pipelines.yml`:
- GitHub integration -> Code validation & unit tests.
- Docker multi-stage builds -> Azure Container Registry (ACR).
- Helm deployment -> AKS Staging.
- Automated smoke tests -> Manual Approval Gate.
- Rolling update deployment -> AKS Production.

---

### Phase 8: Comprehensive Verification & Acceptance Criteria
The migration will be declared complete only when the following are proven:
- [ ] User login and role-based redirect for all 4 roles.
- [ ] Patient registration and demographic updates.
- [ ] Doctor profile management, speciality assignment, and directory search.
- [ ] Concurrency test: 50 concurrent booking attempts for the same doctor slot produce exactly 1 confirmed appointment and 49 conflict rejections.
- [ ] Doctor consultation workspace: note drafting, encounter completion, and addenda.
- [ ] Prescription drafting, atomic issuance, PDF generation, SHA-256 integrity check, and secure download.
- [ ] Append-only clinical audit log enforcement (update and delete attempts are blocked).
- [ ] In-app notification dispatch and unread badge synchronization.
- [ ] Operational KPI reports, daily trends, and CSV/PDF export generation.
- [ ] All 5 containers start cleanly with zero reload mode and passing health probes.
- [ ] Kubernetes pods scale horizontally under simulated load.
