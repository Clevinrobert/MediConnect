# Phase 7A — Notification Service Preservation & Integration Review

**Service:** Notification Service  
**Port:** 8005  
**Directory:** `services/notification-service/`  
**Date:** November 23, 2026  

---

## 1. Notification Service Preservation Status

The Phase 7A Notification Service implementation has been reviewed and verified:
- **Test Baseline:** 33 unit and integration tests passing in `services/notification-service/tests/`.
- **Worker Configuration:** `WORKER_ENABLED=False` is preserved by default to protect against unmigrated database tables in production/development MySQL.
- **Table Ownership:** Owns `notifications` table (Migration `0006`).
- **Logical Schema:** `notification_preferences`, `notification_templates`, `notification_delivery_attempts` are modeled in SQLAlchemy and verified under isolated SQLite tests.

---

## 2. Event Ingestion Interface Contract

New microservices (Telehealth Service, Billing Service) will integrate with Notification Service via its authenticated internal event endpoint:

- **Endpoint:** `POST /api/v1/internal/events`
- **Method:** `POST`
- **HTTP Header:** `X-Internal-Service-Key: <INTERNAL_SERVICE_KEY>`
- **Expected Status:** `202 Accepted`

### Request Schema (`EventIngestRequest`)
```json
{
  "event_type": "TELEHEALTH_SESSION_SCHEDULED",
  "user_id": 1,
  "title": "Telehealth Consultation Scheduled",
  "message": "Your video consultation is scheduled for 2026-12-01 at 10:00 AM.",
  "resource_type": "telehealth_session",
  "resource_id": "session-uuid-12345",
  "deduplication_key": "telehealth-session-12345-scheduled",
  "channels": ["in_app"],
  "payload": {
    "patient_name": "Jane Doe",
    "appointment_date": "2026-12-01",
    "appointment_time": "10:00 AM"
  }
}
```

### Response Schema (`EventIngestResponse`)
```json
{
  "status": "accepted",
  "notification_id": 105,
  "deduplicated": false,
  "dispatched_channels": ["in_app"],
  "message": "Event accepted and dispatched"
}
```

---

## 3. Idempotency and Deduplication Rules

1. **Deduplication Key Composition:**
   - Telehealth: `f"telehealth-{session.id}-{event_type.lower()}"`
   - Billing: `f"invoice-{invoice.id}-{event_type.lower()}"` or `f"payment-{payment.id}-{event_type.lower()}"`
2. **Behavior on Duplicate Ingestion:**
   - If `(user_id, deduplication_key)` already exists in `notifications`, the Notification Service immediately returns `deduplicated=True` and the existing `notification_id`.
   - Zero duplicate records are created.
   - Zero duplicate outbound provider dispatches are triggered.

---

## 4. Known Limitations & Safeguards

1. **At-Least-Once Delivery:** Delivery via external email, SMS, or WhatsApp is at-least-once. Telehealth and Billing events must remain idempotent to account for provider retries.
2. **Privacy Enforcement:** Telehealth and Billing services must never include clinical diagnoses, medical records, or payment card numbers in notification payloads.

