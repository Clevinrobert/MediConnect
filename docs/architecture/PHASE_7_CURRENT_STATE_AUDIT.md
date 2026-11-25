# MediConnect Phase 7 — Current State Architecture Audit

**Date:** November 23, 2026  
**Phase:** 7 (Discovery & Baseline Audit)  
**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Base Branch:** `feature/clinical-service`  
**Base HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  

---

## 1. Executive Summary

This architecture discovery audit establishes the baseline environment of the MediConnect healthcare platform before implementing Phase 7 (Telehealth Service, Billing Service, Notification Integration, and Cross-Service Verification).

The platform is in the process of extracting domains from an original Django monolith into autonomous FastAPI microservices backed by a transitional shared MySQL 8.4 database.

---

## 2. Platform Service Topology & Port Allocation

| Service | Port | Status | Primary Technology | Authoritative Domain Ownership |
|---|---:|---|---|---|
| **Identity Service** | 8001 | Extracted | FastAPI / SQLAlchemy | Users, authentication, roles, tokens |
| **Patient & Provider Service** | 8002 | Extracted | FastAPI / SQLAlchemy | Patient profiles, doctor profiles, schedules |
| **Appointment Service** | 8003 | Extracted | FastAPI / SQLAlchemy | Appointments, bookings, slot availability |
| **Clinical Service** | 8004 | Extracted | FastAPI / SQLAlchemy | Consultations, amendments, prescriptions, audit logs |
| **Notification Service** | 8005 | Extracted (Phase 7A) | FastAPI / SQLAlchemy | In-app notifications, preferences, delivery worker |
| **Telehealth Service** | **8006** | **Phase 7B Target** | FastAPI / SQLAlchemy | Video consultation sessions, participants, events |
| **Billing Service** | **8007** | **Phase 7C Target** | FastAPI / SQLAlchemy | Invoices, invoice items, payments, refunds, transactions |
| **Django Monolith** | 8080/8000 | Transitional | Django 6.1.3 | Legacy views, admin portal, original migrations |

*Port Verification:* Both Port **8006** and Port **8007** were verified completely free with zero TCP listener conflicts.

---

## 3. Database Architecture & Table Inventory

The current system relies on a transitional shared MySQL database schema (`mediconnect`).

### 3.1 Physically Existing Tables in Shared Database
- `users` (Identity domain)
- `patient_profiles`, `doctor_profiles`, `doctor_schedules`, `doctor_breaks`, `doctor_holidays` (Patient & Provider domain)
- `appointments` (Appointment domain)
- `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs` (Clinical domain)
- `notifications` (Notification domain — Migration `0006_add_notification_model.py`)

### 3.2 Logical / Proposed Tables (Not Yet Executed on Shared MySQL)
- `notification_preferences`, `notification_templates`, `notification_delivery_attempts`
- `telehealth_sessions`, `session_participants`, `session_events` (Telehealth domain)
- `invoices`, `invoice_items`, `payments`, `refunds`, `transactions` (Billing domain)

**Critical Invariant:**
No microservice will execute `Base.metadata.create_all()` against the shared MySQL database. All new service models run against isolated SQLite in-memory test databases (`StaticPool`) during testing.

---

## 4. Security & Inter-Service Authentication Architecture

1. **End-User Authentication (JWT HMAC-SHA256):**
   - Issued by Identity Service.
   - Shared verification key: `DJANGO_SECRET_KEY`.
   - Claims: `user_id`, `sub`, `email`, `role`/`roles`, `exp`, `iat`.
   - Verified statelessly in constant time via `hmac.compare_digest`.
2. **Inter-Service Machine-to-Machine (M2M) Authentication:**
   - Transport: HTTP Header `X-Internal-Service-Key`.
   - Secret: `INTERNAL_SERVICE_KEY` (falls back to `DJANGO_SECRET_KEY`).
   - Constant-time verification prevents timing side-channel attacks.
3. **Clinical Privacy Invariant:**
   - Telehealth, Billing, and Notification services must NEVER store, log, or transmit protected health information (PHI) such as diagnostic conclusions, medication names, dosages, or private clinical consultation notes.

---

## 5. Risks and Mitigations

| Risk Identified | Severity | Mitigation Strategy |
|---|---|---|
| **Cafe POS Environment Interference** | Critical | Strictly maintain isolation. Zero Docker container or volume commands directed at Cafe POS. |
| **Accidental MySQL DDL Execution** | High | Default `USE_SQLITE_FALLBACK=True` in tests; never invoke `create_all()` at startup. |
| **Distributed Transaction Failures** | High | Implement at-least-once idempotency, explicit status checks, and resilient HTTP client retries. |
| **PII/PHI Leakage in Video/Billing Logs** | High | Mask all identifiers, meeting tokens, card references, and emails/phones across all logs. |

---

## 6. Recommended Phase 7 Implementation Order

1. **Stage 0:** Discovery audit (Completed).
2. **Phase 7A Review:** Notification Service preservation review.
3. **Phase 7B:** Telehealth Service foundation, models, meeting provider abstraction, appointment integration, and tests.
4. **Phase 7C:** Billing Service foundation, models, payment provider abstraction, decimal financial logic, and tests.
5. **Phase 7D:** Cross-service integration, full regression matrix, and final documentation.

