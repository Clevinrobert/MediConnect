# MediConnect — Phase 7A Notification Service Architecture & Domain Audit

**Document Version:** 1.0.0  
**Audit Date:** November 23, 2026  
**Service:** Notification Service  
**Target Port:** 8005  
**Auditor:** Senior Software Architect, Security Engineer, Database Reliability Engineer  

---

## 1. Executive Summary

This architecture audit evaluates the existing notification capabilities across the MediConnect monolith and extracted microservices in preparation for Phase 7A (Notification Service Extraction).

The audit confirms:
1. **Existing Database Entity:** Exactly **one physical table** currently exists in the database schema: `notifications` (created in Django migration `0006_add_notification_model.py`). No physical tables currently exist for notification preferences, templates, or external delivery attempts.
2. **Current Workflow Mode:** Notifications are currently **in-app database records** only. No external provider integrations (SMTP, Twilio SMS, WhatsApp Business API) were previously wired into active execution paths.
3. **Producer & Consumer Ecosystem:** Notification generation is triggered on appointment lifecycle events (booking, confirmation, rescheduling, cancellation) and clinical events (consultation completion, prescription issuance). Consumers are patient and doctor web portals polling unread counts and listing notifications.
4. **Clinical Privacy Guarantee:** Existing notification logic strictly sanitizes notification payloads: no diagnoses, medications, dosages, examination notes, or private clinical observations are ever included in notification titles or message bodies.

---

## 2. Inventory of Existing Code & Artifacts

| Component | Repository Path | Responsibility & Current State |
| :--- | :--- | :--- |
| **Migration 0006** | `backend/django_app/apps/core/migrations/0006_add_notification_model.py` | Authoritative MySQL DDL for the `notifications` table, including unique deduplication constraint. |
| **Core Model** | `backend/django_app/apps/core/models.py` (lines 749–779) | Django ORM `Notification` model definition. |
| **Shared Service** | `backend/shared/services/notification_service.py` | Centralized business logic: creation, listing, unread counting, read marking, and domain triggers (`notify_appointment_*`, `notify_consultation_*`). |
| **FastAPI Controller** | `backend/fastapi_app/api/v1/notifications.py` | Legacy monolithic FastAPI router exposing `/notifications`, `/unread-count`, and `/read` endpoints. |

---

## 3. Database Schema & Parity Analysis

The `notifications` table created by Migration `0006` exhibits the following authoritative structure:

```sql
CREATE TABLE notifications (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    resource_type VARCHAR(50) DEFAULT '' NOT NULL,
    resource_id VARCHAR(50) DEFAULT '' NOT NULL,
    is_read BOOLEAN DEFAULT FALSE NOT NULL,
    created_at DATETIME(6) NOT NULL,
    read_at DATETIME(6) NULL,
    deduplication_key VARCHAR(128) NULL,
    CONSTRAINT unique_user_deduplication_key UNIQUE (user_id, deduplication_key),
    CONSTRAINT fk_notifications_user_id FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX notificatio_user_id_a4dd5c_idx (user_id, is_read),
    INDEX notificatio_user_id_611c58_idx (user_id, created_at DESC),
    INDEX notifications_event_type_idx (event_type),
    INDEX notifications_created_at_idx (created_at),
    INDEX notifications_dedup_idx (deduplication_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

### Critical Observations:
- **Deduplication Strategy:** MySQL permits multiple `NULL` values in unique constraints. Therefore, system-wide announcements pass `deduplication_key=NULL`, while specific lifecycle triggers pass deterministic keys (e.g. `APPOINTMENT_BOOKED:101`), preventing duplicate records upon network retries.
- **Unapplied Table Protection:** The existing service layer contains defensive try/except handling (`OperationalError: 1146 Table doesn't exist`) ensuring that if the table is pending DBA execution, application flows degrade gracefully without crashing.

---

## 4. Existing Notification Workflows & Trigger Matrix

| Event Name | Producer Trigger | Recipient(s) | Title | Message Template | Deduplication Key Pattern |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `APPOINTMENT_BOOKED` | Appointment created | Patient & Doctor | *"Appointment Scheduled"* / *"New Appointment Scheduled"* | Confirms appointment date and start time with doctor name | `APPOINTMENT_BOOKED:<apt_id>` |
| `APPOINTMENT_CONFIRMED` | Receptionist/Doctor confirms | Patient | *"Appointment Confirmed"* | Confirms scheduled date, time, and physician | `APPOINTMENT_CONFIRMED:<apt_id>` |
| `APPOINTMENT_RESCHEDULED`| Reschedule executed | Patient & Doctor | *"Appointment Rescheduled"* | Details updated date and time slot | `APPOINTMENT_RESCHEDULED:<apt_id>:<timestamp>` |
| `APPOINTMENT_CANCELLED`  | Cancellation executed | Patient & Doctor | *"Appointment Cancelled"* | Communicates cancellation and clean reason | `APPOINTMENT_CANCELLED:<apt_id>` |
| `CONSULTATION_COMPLETED`| Doctor finalizes encounter | Patient | *"Consultation Completed"* | Informs patient medical summary is available online (zero clinical findings disclosed) | `CONSULTATION_COMPLETED:<consult_id>` |
| `PRESCRIPTION_ISSUED`   | Doctor issues electronic Rx | Patient | *"Prescription Issued"* | Informs patient Rx is issued and PDF download is ready (zero drug names disclosed) | `PRESCRIPTION_ISSUED:<rx_id>` |

---

## 5. Provider & Channel Analysis

1. **Email Channel (SMTP):**
   - Current state: Not configured or implemented in monolith.
   - Proposed target: Pluggable `EmailProvider` implementing an abstract `NotificationProvider` interface. Supports SMTP via standard Python `smtplib` / `aiosmtplib`, gated by `EMAIL_ENABLED=true`.
2. **SMS Channel:**
   - Current state: Not configured or implemented.
   - Proposed target: Pluggable `SMSProvider` supporting an abstract vendor interface (Twilio / AWS SNS / Generic HTTP webhook), gated by `SMS_ENABLED=true`.
3. **WhatsApp Channel:**
   - Current state: Not configured or implemented.
   - Proposed target: Pluggable `WhatsAppProvider` supporting Twilio WhatsApp API / Meta Cloud API, gated by `WHATSAPP_ENABLED=true`.
4. **Testing Safety Invariant:** Automated tests must never attempt live SMTP or cellular messaging. All providers must be mocked during test runs.

---

## 6. Service Boundaries & Proposed Architecture

The extracted **Notification Service (Port 8005)** will operate with strict domain separation:

```mermaid
graph TD
    Client["Client / Web Portal"] -->|Port 8005| NotifService["Notification Service"]
    Identity["Identity Service (Port 8001)"] -->|HMAC-SHA256 Token Auth| NotifService
    ApptService["Appointment Service (Port 8003)"] -->|Internal REST Events| NotifService
    ClinService["Clinical Service (Port 8004)"] -->|Internal REST Events| NotifService

    subgraph Notification Service Domain
        NotifService --> Router["FastAPI Router (/api/v1)"]
        Router --> NotifMgr["Notification & Preference Service"]
        Router --> TemplateEng["Safe Template Engine"]
        NotifMgr --> Worker["Background Delivery Worker"]
        Worker --> Providers["Provider Abstractions (Email, SMS, WhatsApp)"]
        NotifMgr --> Repo["SQLAlchemy 2.0 Repositories"]
        Repo --> DB[("MySQL 8.4 (notifications)")]
    end
```

### In-Scope Domain Ownership
- In-app notification creation, retrieval, badge counts, and read status.
- Notification preferences (user opt-in/opt-out per channel and event type).
- Safe parameterized notification templates (with strict HTML escaping and anti-injection defenses).
- External channel delivery orchestration with exponential backoff retries and delivery attempt tracking.
- Internal service-to-service REST event ingestion (`POST /api/v1/internal/events`).

### Out-of-Scope (Preserved in External Services)
- User credentials and tokens (Identity Service, Port 8001).
- Doctor and patient profiles (Patient & Provider Service, Port 8002).
- Appointment booking, slots, and schedules (Appointment Service, Port 8003).
- Clinical consultation records and prescriptions (Clinical Service, Port 8004).

---

## 7. Migration & Compatibility Risks

1. **Physical Table Availability for New Features:**  
   The existing MySQL schema owns `notifications`, but does NOT own physical tables for `notification_preferences`, `notification_templates`, or `notification_delivery_attempts`.  
   *Mitigation Strategy:* In accordance with Critical Safety Rule 2.3, do not execute unapproved migrations. Map `Notification` directly to `notifications`. For preferences, templates, and delivery attempts, implement SQLAlchemy declarative models and repository abstractions that operate against the database when tables exist, and provide resilient in-memory / schema fallback during development and isolated testing. Prepare a formal migration design document (`NOTIFICATION_SERVICE_DATABASE_MAPPING.md`) for future DBA execution.
2. **Monolith Dual-Write Coexistence:**  
   The monolith Django application will continue to run during extraction. Direct calls to `backend/shared/services/notification_service.py` will continue to read/write `notifications`.  
   *Mitigation Strategy:* Maintain exact column and index parity in SQLAlchemy models so both runtimes can safely interact with the `notifications` table without schema conflicts.

---

## 8. Audit Conclusion

The notification domain is thoroughly mapped and ready for Phase 7A extraction. Port `8005` is verified free. Implementation will begin with the service foundation and adhere strictly to all safety and isolation rules.

