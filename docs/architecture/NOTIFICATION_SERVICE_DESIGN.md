# MediConnect Notification Service — Architecture Design

**Service:** Notification Service  
**Phase:** 7A  
**Port:** 8005  
**Framework:** FastAPI / Python 3.14  
**ORM:** SQLAlchemy 2.0  
**Database:** Existing MySQL 8.4 transitional shared database  
**Service Directory:** `services/notification-service/`

---

## 1. Executive Summary

The MediConnect Notification Service is an autonomous microservice responsible for ingesting, managing, rendering, and delivering multi-channel notifications across the MediConnect healthcare platform. It decouples asynchronous notifications (in-app updates, transactional emails, SMS alerts, and WhatsApp messages) from core transactional microservices (Appointment Service, Clinical Service, Identity Service, and Patient & Provider Service).

```
                      +-----------------------------+
                      |   Clinical / Appointment    |
                      |      Identity Services      |
                      +--------------+--------------+
                                     |
                                     | (POST /api/v1/internal/events)
                                     v
                      +-----------------------------+
                      | Notification Service (8005) |
                      +--------------+--------------+
                                     |
              +----------------------+----------------------+
              |                      |                      |
              v                      v                      v
     +-----------------+    +-----------------+    +-----------------+
     | In-App Storage  |    | Email Provider  |    | SMS / WhatsApp  |
     | (notifications) |    | (SMTP / Mock)   |    | (Twilio/Meta)   |
     +-----------------+    +-----------------+    +-----------------+
```

---

## 2. Architectural Boundaries and Ownership

### 2.1 Table Ownership
The Notification Service is the sole authoritative writer and owner of:
1. **`notifications`**: The physical table originating in Django monolith Migration `0006_add_notification_model.py`.
2. **`notification_preferences`**: User-level channel opt-in/opt-out configurations.
3. **`notification_templates`**: Safe, anti-injection templates for standardized notifications.
4. **`notification_delivery_attempts`**: Audit trail and retry queue for dispatch attempts.

### 2.2 Boundary Invariants
- **Zero Monolith Writes**: The Django monolith and other services must never write directly to `notifications`. All event dispatches occur via `POST /api/v1/internal/events` or `POST /api/v1/internal/notifications`.
- **Identity Isolation**: User identities are referenced purely by `user_id` (`BigInteger`). No cross-service foreign keys are enforced at runtime against Identity Service tables.
- **Clinical Privacy Invariant**: Notifications MUST NOT contain private protected health information (PHI) such as diagnostic conclusions, medication names, dosages, or clinical consultation notes. Prescriptions and consultations trigger notifications of availability only.

---

## 3. Core Components

### 3.1 Ingestion Engine
Receives event payloads from peer services via constant-time HMAC-SHA256 authenticated internal endpoints. Performs deduplication using `(user_id, deduplication_key)` before triggering downstream channel workers.

### 3.2 Provider Abstraction Layer
A unified `NotificationProvider` abstract interface powers all dispatch mechanisms:
- `InAppProvider`: Commits records to the database.
- `EmailProvider`: Supports standard live SMTP with TLS/SSL as well as structured mock delivery.
- `SMSProvider`: Connects to Twilio SMS or operates in zero-egress mock mode.
- `WhatsAppProvider`: Interfaces with Meta Cloud API / Twilio WhatsApp or zero-egress mock mode.

### 3.3 Delivery Worker & Exponential Backoff
An asynchronous in-process background task periodically polls pending delivery attempts. When temporary provider errors occur:
- Retry interval follows exponential backoff: $t_{\text{retry}} = \text{base} \times 2^{\text{retry\_count}}$
- Attempts are capped at `max_retries` (default 3), after which they transition to `dead_letter` status for manual administrative review.

### 3.4 Safe Anti-Injection Template Engine
Enforces HTML sanitization (`html.escape`) and token substitution (`{variable}`). Context dictionaries are scrubbed of sensitive clinical keys prior to rendering.

