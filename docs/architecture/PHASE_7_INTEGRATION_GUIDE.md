# Phase 7 Microservices Master Integration Guide

**Project:** MediConnect  
**Architecture:** 7 Independent FastAPI Microservices + Django Legacy Monolith  
**Status:** Phase 7 Complete

---

## 1. Services & Ports Map

| Service Name | Port | Base URL | Primary Role |
|---|:---:|---|---|
| **Identity Service** | 8001 | `http://localhost:8001` | Authentication, JWT token issuance, User roles |
| **Patient & Provider Service** | 8002 | `http://localhost:8002` | Patient records, Doctor profiles, Schedules, Breaks |
| **Appointment Service** | 8003 | `http://localhost:8003` | Appointment booking, Status lifecycle, Slots |
| **Clinical Service** | 8004 | `http://localhost:8004` | Consultations, Prescriptions, Document signing |
| **Notification Service** | 8005 | `http://localhost:8005` | Alerts, Emails, SMS, WhatsApp dispatching |
| **Telehealth Service** | 8006 | `http://localhost:8006` | Virtual video rooms, Participant tokens, Webhooks |
| **Billing Service** | 8007 | `http://localhost:8007` | Invoices, Payments, Refunds, Transaction ledger |

---

## 2. Cross-Service Communication Matrix

| Source Service | Target Service | Endpoint | Method | Authentication | Purpose | Failure Mode Handling |
|---|---|---|:---:|---|---|---|
| **Clinical (8004)** | Appointment (8003) | `/api/v1/internal/appointments/{id}/clinical-status` | POST | `X-Internal-Service-Key` | Mark appointment completed after consultation | Non-blocking retry; logs error; consultation saved |
| **Clinical (8004)** | Patient & Provider (8002) | `/api/v1/doctors/{id}` | GET | Bearer / Internal Key | Verify doctor license and active status | Fails consultation creation if provider invalid |
| **Clinical (8004)** | Notification (8005) | `/api/v1/notifications` | POST | `X-Internal-Service-Key` | Dispatch prescription notification | Non-blocking; consultation succeeds even if alert fails |
| **Telehealth (8006)** | Appointment (8003) | `/api/v1/internal/appointments/{id}` | GET | `X-Internal-Service-Key` | Validate appointment status and participants | Rejects room creation if appointment invalid |
| **Telehealth (8006)** | Notification (8005) | `/api/v1/notifications` | POST | `X-Internal-Service-Key` | Send virtual room link to patient & doctor | Non-blocking; session created regardless |
| **Billing (8007)** | Appointment (8003) | `/api/v1/internal/appointments/{id}` | GET | `X-Internal-Service-Key` | Validate appointment and patient matching | Rejects invoice creation if appointment mismatched |
| **Billing (8007)** | Notification (8005) | `/api/v1/notifications` | POST | `X-Internal-Service-Key` | Send invoice notice and payment receipt | Non-blocking; payment captured even if alert fails |

---

## 3. Standard Authentication Patterns

1. **User Bearer Authentication:**
   - Clients send `Authorization: Bearer <JWT_TOKEN>` issued by Identity Service (Port 8001).
   - Microservices decode the payload using standard HMAC-SHA256 (`JWT_SECRET_KEY`).
   - Extract user identity (`sub`), role (`role`), and check expiration (`exp`).
2. **Service-to-Service Internal Authentication:**
   - Microservices communicate internally using HTTP header `X-Internal-Service-Key: <INTERNAL_SERVICE_KEY>`.
   - Internal endpoints (e.g. `/api/v1/internal/*`) enforce constant-time signature comparison.

---

## 4. Failure Mode Resiliency Principles

1. **Asynchronous & Non-Blocking Notifications:**
   - Calls to Notification Service (Port 8005) never block primary business transactions. If Notification Service is restarting or unavailable, Clinical, Telehealth, and Billing operations still succeed cleanly, logging warnings for retry.
2. **Deterministic Fallbacks:**
   - Telehealth and Billing services employ provider interfaces (`MeetingProvider`, `BasePaymentProvider`) with deterministic mock fallbacks. Local development and offline test environments operate without external SaaS dependencies.
3. **Idempotent Retries:**
   - Billing payments support `idempotency_key` strings. Network timeouts on payment requests can be safely retried without risk of duplicate customer charges.

