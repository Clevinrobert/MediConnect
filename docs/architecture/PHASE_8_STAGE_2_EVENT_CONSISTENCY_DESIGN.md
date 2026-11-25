# Phase 8 Stage 2 — Transactional Outbox, Event Consistency & Consumer Deduplication Design

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Distributed Systems Architect & Reliability Engineer  

---

## 1. Executive Summary

In a Database-per-Service architecture, maintaining consistency across distributed microservice boundaries without distributed transactions (2PC) requires reliable asynchronous messaging. If an application updates its database and attempts to publish an HTTP event or message in separate network steps, a crash or network partition between the steps results in dual-write data inconsistency (the database update is committed, but the notification or peer update is lost forever).

This document audits the current state of outbox persistence across all 7 services, designs a standardized enterprise event envelope, details the **Transactional Outbox Pattern** with at-least-once delivery, and specifies idempotent consumer deduplication.

---

## 2. Implementation Audit Across Seven Services

| Service | Port | Outbox Implemented? | Physical Outbox Table | Consumer Deduplication Table? | Retry Mechanism | Zombie Claim Recovery? | Remaining Synchronous Cross-Service Calls |
|---|---:|:---:|---|:---:|---|:---:|---|
| **Identity** | 8001 | No | None | No | N/A | N/A | None (Root Auth) |
| **Patient & Provider** | 8002 | No | None | No | N/A | N/A | None |
| **Appointment** | 8003 | **NO** (Prospective) | None | No | In-memory retry | No | Calls Notification Service synchronously via HTTP; logs warning on failure |
| **Clinical** | 8004 | **NO** (Prospective) | None | No | N/A | N/A | Calls Appointment Service synchronously (`GET /internal/appointments`) |
| **Notification** | 8005 | N/A (Consumer) | None | **YES (`consumed_events`)** | Exponential backoff | N/A | Dispatches to external email/SMS providers |
| **Telehealth** | 8006 | **YES** | `outbox_events` (Table #31) | In-memory | Exponential backoff | Yes (`claimed_at` cutoff) | Calls Appointment Service synchronously to verify appointment |
| **Billing** | 8007 | **YES** | `outbox_events` (Table #38) | In-memory webhook table | Exponential backoff (5 retries) | Yes (`claimed_at` cutoff 10m) | Calls Notification Service asynchronously via Outbox Dispatcher |

### Key Architectural Findings
1. **Outbox Maturity in Billing & Telehealth:** Both Billing Service and Telehealth Service have fully implemented physical `outbox_events` tables with atomic single-transaction commit semantics, exponential backoff, dead-letter queuing (`dead_letter`), and zombie claim recovery (`claimed_at` cutoff).
2. **Outbox Deficit in Appointment & Clinical:** Appointment Service still relies on synchronous HTTP dispatch to Notification Service. If Notification Service is down during booking, a warning is logged, but the notification is lost. **Stage 2 specifies the migration of Appointment and Clinical services to the physical Outbox pattern.**
3. **Idempotent Consumer Deduplication in Notification Service:** Notification Service implements `consumed_events` (Table #26), which guarantees that duplicate deliveries of the same `event_uuid` are detected and discarded without duplicate message dispatch.

---

## 3. Standardized MediConnect CloudEvents-Compliant Envelope

All microservices will standardize on a unified JSON event schema adhering to CloudEvents v1.0 specifications:

```json
{
  "event_id": "c7a8b9d0-1234-4567-89ab-cdef01234567",
  "event_type": "mediconnect.appointment.booked",
  "event_version": "1.0",
  "source": "mediconnect.appointment_service",
  "aggregate_type": "appointment",
  "aggregate_id": "501",
  "occurred_at": "2026-11-24T14:30:00.000000Z",
  "correlation_id": "corr-uuid-9876-5432",
  "causation_id": "req-uuid-1122-3344",
  "payload": {
    "appointment_id": 501,
    "patient_id": 10,
    "doctor_id": 1,
    "department_id": 1,
    "appointment_date": "2026-11-25",
    "start_time": "10:00:00",
    "end_time": "10:30:00",
    "recipient_email": "patient10@hospital.test",
    "patient_name": "Jane Doe",
    "doctor_name": "Dr. Sarah Smith",
    "department_name": "Cardiology"
  }
}
```

### Envelope Field Definitions
- `event_id`: Universally unique identifier (UUIDv4) for deduplication.
- `event_type`: Dot-delimited hierarchical domain identifier (`mediconnect.<domain>.<action>`).
- `aggregate_id`: Primary key of the originating domain entity (e.g., appointment ID).
- `correlation_id`: Trace ID propagating across asynchronous boundaries for distributed tracing.
- `causation_id`: ID of the command or direct trigger that caused this event.
- `payload`: Self-contained business payload, including denormalized recipient data to eliminate cross-service callback queries.

---

## 4. End-to-End Consistency Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor Patient
    participant Service as Producer (e.g. Appointment Service)
    participant DB as Producer MySQL DB
    participant Dispatcher as Background Outbox Dispatcher
    participant Consumer as Consumer (Notification Service)
    participant ConsumerDB as Consumer MySQL DB

    Patient->>Service: POST /api/v1/appointments/ (Book slot)
    critical Single Atomic MySQL Transaction
        Service->>DB: INSERT INTO appointments (...)
        Service->>DB: INSERT INTO outbox_events (event_uuid, status='pending', payload)
        Service->>DB: COMMIT Transaction
    end
    Service-->>Patient: HTTP 201 Created

    loop Every 2 Seconds
        Dispatcher->>DB: SELECT * FROM outbox_events WHERE status='pending' LIMIT 50 FOR UPDATE SKIP LOCKED
        Dispatcher->>DB: UPDATE outbox_events SET status='processing', claimed_at=NOW()
        Dispatcher->>Consumer: POST /api/v1/events/ (Dispatch payload)
        
        critical Consumer Deduplication
            Consumer->>ConsumerDB: INSERT INTO consumed_events (event_uuid)
            alt Duplicate Detected (Error 1062)
                ConsumerDB-->>Consumer: UniqueConstraintViolation
                Consumer-->>Dispatcher: HTTP 200 OK (Idempotently acknowledged)
            else New Event
                Consumer->>Consumer: Render Template & Dispatch Email
                Consumer-->>Dispatcher: HTTP 200 OK
            end
        end
        
        Dispatcher->>DB: UPDATE outbox_events SET status='delivered', processed_at=NOW()
    end
```

---

## 5. Failure Scenarios, Dead-Letter Queues & Poison Events

### 5.1 Exponential Backoff & Jitter
When a peer consumer returns HTTP 5xx or experiences network timeouts:
$$\text{delay} = \text{base\_delay} \times 2^{(\text{attempt} - 1)} + \text{random\_jitter}$$
Where $\text{base\_delay} = 2.0\text{ seconds}$, $\text{max\_attempts} = 5$.
Events remain in `outbox_events` with status `'failed'` and `next_retry_at` set to the future timestamp.

### 5.2 Dead-Letter State (`dead_letter`)
If an event fails after 5 attempts:
1. Status transitions to `'dead_letter'`.
2. `last_error` records the exact HTTP response or stack trace.
3. An alert is logged for operational inspection.
4. The dispatcher continues processing other pending events (poison events never block the queue).
5. Administrators can re-queue dead-letter events via `POST /api/v1/admin/outbox/requeue`.

### 5.3 Zombie Worker Claim Recovery
If a dispatcher container crashes mid-dispatch while holding events in `'processing'` status:
- A recovery query runs every 5 minutes:
  ```sql
  UPDATE outbox_events 
  SET status = 'pending', claimed_at = NULL 
  WHERE status = 'processing' 
    AND claimed_at < NOW() - INTERVAL 10 MINUTE;
  ```
- Events are returned to `'pending'` and re-dispatched safely.

---

## 6. Outbox Retention & Housekeeping Policy

To prevent unbounded table growth in high-volume environments:
1. Delivered events (`status = 'delivered'`) are retained for **14 days** for auditability.
2. An automated daily MySQL scheduled event or Celery/cron task executes:
   ```sql
   DELETE FROM outbox_events 
   WHERE status = 'delivered' 
     AND processed_at < NOW() - INTERVAL 14 DAY;
   ```
3. `consumed_events` records in Notification Service are pruned after **30 days**.

