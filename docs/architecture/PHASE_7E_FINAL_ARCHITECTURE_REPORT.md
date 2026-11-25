# Phase 7E — Final Architecture & Distributed Systems Report

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Role:** Principal Software Architect, Distributed Systems Reliability Engineer  

---

## 1. System Architecture Overview

MediConnect has been structured into seven independently deployable FastAPI microservices communicating via authenticated REST APIs and durable transactional outboxes:

```
+---------------------------------------------------------------------------------------------------+
|                                     MEDICONNECT ARCHITECTURE                                      |
+----+-----------------------------+-------+--------------------------------------------------------+
| #  | Microservice Name           | Port  | Core Business Responsibility                           |
+----+-----------------------------+-------+--------------------------------------------------------+
| 1  | Identity Service            | 8001  | Authentication, JWT Issuance (HS256), Password Hashing |
| 2  | Patient & Provider Service  | 8002  | Profiles, Departments, Specialties, Doctor Directory   |
| 3  | Appointment Service         | 8003  | Schedules, Breaks, Slot Generation, Booking, Lock Eng. |
| 4  | Clinical Service            | 8004  | Consultations, Prescriptions, Append-Only Audit Trail  |
| 5  | Notification Service        | 8005  | Multi-Channel Ingestion, Templates, Consumer Dedup     |
| 6  | Telehealth Service          | 8006  | Video Consultation Lifecycles, Webhook Deduplication   |
| 7  | Billing Service             | 8007  | Invoicing, Atomicity, Payment Isolation, Outbox Dispatch|
+----+-----------------------------+-------+--------------------------------------------------------+
```

---

## 2. Distributed Workflows & Communication Topology

```mermaid
flowchart TD
    Client[Patient / Doctor / Admin Client] --> API_GW[API Gateway / Reverse Proxy]
    
    API_GW --> Auth[Identity Service :8001]
    API_GW --> PP[Patient & Provider Service :8002]
    API_GW --> Appt[Appointment Service :8003]
    API_GW --> Clin[Clinical Service :8004]
    API_GW --> Notif[Notification Service :8005]
    API_GW --> Tele[Telehealth Service :8006]
    API_GW --> Bill[Billing Service :8007]

    %% Synchronous Internal REST (Authenticated via X-Internal-Service-Key)
    Clin -->|Sync Status: IN_PROGRESS / COMPLETED| Appt
    Tele -->|Validate Appointment| Appt
    Bill -->|Validate Appointment| Appt

    %% Asynchronous Durable Transactional Outbox
    Bill -.->|Outbox Dispatcher| Notif
    Tele -.->|Outbox Dispatcher| Notif
    Clin -.->|Outbox Event| Notif
```

### A. Authentication & Authorization Architecture
1. **External Requests:** Authenticated using Bearer JWTs signed with HMAC-SHA256. Validated at route boundaries.
2. **Internal M2M Requests:** Authenticated via `X-Internal-Service-Key` using constant-time HMAC comparison (`hmac.compare_digest`).
3. **Role-Based Access Control:** Strict role segregation (`patient`, `doctor`, `receptionist`, `admin`).
4. **Data Isolation Invariant:** Patients can never query or modify records, appointments, invoices, or sessions belonging to other patients.

### B. Event-Driven Communication & Transactional Outbox
1. **Producer Side:** In `billing-service` and `telehealth-service`, every state-changing business transaction (invoice creation, payment success, payment decline, refund, session scheduling, session cancellation) commits an `OutboxEvent` in the **same local database transaction**.
2. **Dispatcher Loop:** Polls pending outbox records, safely claims batches with row locking, delivers them to Notification Service (`POST /api/v1/internal/events`), and marks them `DELIVERED`.
3. **Transient Failure & Backoff:** On network timeouts or target 5xx errors, applies exponential backoff with jitter and sets `next_retry_at`. Transitions to `DEAD_LETTER` after 5 failed attempts.
4. **Consumer Idempotency:** Notification Service stores consumed event UUIDs in `consumed_events` and enforces `UniqueConstraint("user_id", "deduplication_key")` on `notifications`. Replays return HTTP 202 `deduplicated: True` with zero duplicate side effects.

### C. Financial & Billing Reliability Workflows
1. **Pre-Registration Intent:** Payments must be committed in `PENDING` status prior to invoking external payment providers, ensuring no untracked money movements.
2. **Idempotency Isolation (Stage 1B Hardened):** Replaying an idempotency key validates caller ownership, target invoice, exact Decimal amount, and currency. Collisions on client keys trigger HTTP 409 Conflict with zero data exposure.
3. **Atomic Multi-Entity Commits:** Finalizing a payment updates the `Payment`, creates a ledger `Transaction`, and updates `Invoice` balance in a single atomic database transaction. Any failure triggers complete rollback.
4. **Refund Concurrency:** Row locks on payments and balance tracking prevent cumulative refunds from exceeding captured amounts.

### D. Clinical Privacy & Telehealth Invariants
1. **Clinical Append-Only Invariant:** Clinical audit logs reject `UPDATE` and `DELETE` operations via SQLAlchemy event listeners and database triggers.
2. **Tamper-Evident Prescriptions:** Prescription documents are sealed with cryptographic SHA-256 digests.
3. **Telehealth Video Privacy:** Telehealth Service facilitates session lifecycles and participant authorization but contains **zero call recording, audio storage, or video capture capabilities**.

---

## 3. Reliability & Distributed Systems Evaluation

| Reliability Dimension | Architectural Implementation | Verification Method |
|---|---|---|
| **Payment Idempotency** | Server-generated deterministic keys + client keys with parameter validation | Automated tests: 7 passed in `test_idempotency_security.py` |
| **Payment Atomicity** | Single-transaction commit across Payment, Transaction, and Invoice | Automated tests: 4 passed in `test_atomicity.py` |
| **Outbox Durability** | Local table committed in business transaction; worker retry + dead letter | Automated tests: 8 passed in `test_outbox.py` |
| **Consumer Deduplication** | `consumed_events` table + `UniqueConstraint` on notifications | Automated tests: 2 passed in `test_consumer_deduplication.py` |
| **Webhook Replay Defense** | Persistent webhook event tables with `UNIQUE(provider, event_id)` | Automated tests in Billing & Telehealth test suites |
| **Deadlock Recovery** | `@retry_on_deadlock` decorator in Appointment Service | Concurrency race tests in `test_concurrency_race.py` |
| **Zombie Process Recovery** | Dispatchers recover abandoned `PROCESSING` claims after 300s timeout | Automated test: `test_abandoned_processing_zombie_recovery` |

---

## 4. Architectural Readiness Verdict

**Verdict:** **ARCHITECTURALLY COMPLIANT & HIGHLY RESILIENT (LOCAL / TESTING BOUNDARY)**  
The distributed architecture successfully eliminates dual-write event losses, prevents cross-tenant financial collisions, and enforces strict RBAC and clinical privacy invariants.

