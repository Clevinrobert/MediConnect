# Phase 7E Stage 7 — Database Migration Plan & Deployment Strategy

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Role:** Principal Database Architect, Infrastructure Reliability Engineer  

---

## 1. Executive Summary

This document specifies the target database migration plan required to transition MediConnect from the hybrid Django-monolith/microservice database state to a fully migrated, resilient production relational schema.

> [!IMPORTANT]
> **SAFETY DIRECTIVE:** This migration plan is an architectural blueprint. In strict compliance with Global Safety Rule #8, **no DDL or migration commands are executed against the running shared MySQL instance (port 3306)**. All designs are validated using SQLAlchemy 2.0 DDL compilation against isolated test harnesses.

---

## 2. Table Creation Order & Dependency Graph

To prevent foreign-key constraint violations and deadlocks during rollout, tables must be provisioned in the following strict topological order:

```mermaid
flowchart TD
    subgraph Phase 1: Existing Base Tables (Migrations 0001-0007)
        Users[users / roles] --> Profiles[patient_profiles / doctor_profiles]
        Profiles --> Appointments[appointments / schedules]
        Appointments --> Clinical[consultations / prescriptions]
        Users --> NotificationsBase[notifications]
    end

    subgraph Phase 2: Notification Service Extensions
        NotificationsBase --> NotifPrefs[notification_preferences]
        NotificationsBase --> NotifTemplates[notification_templates]
        NotificationsBase --> NotifDelivery[notification_delivery_attempts]
        NotifDelivery --> ConsumedEvents[consumed_events]
    end

    subgraph Phase 3: Telehealth Service Tables
        Appointments --> TelehealthSessions[telehealth_sessions]
        TelehealthSessions --> SessionParts[session_participants]
        TelehealthSessions --> SessionEvents[session_events]
        SessionEvents --> TelehealthWebhooks[telehealth_webhook_events]
        TelehealthWebhooks --> TelehealthOutbox[outbox_events_telehealth]
    end

    subgraph Phase 4: Billing Service Tables
        Appointments --> Invoices[invoices]
        Invoices --> InvoiceItems[invoice_items]
        Invoices --> Payments[payments]
        Payments --> Refunds[refunds]
        Payments --> Transactions[transactions]
        Transactions --> BillingWebhooks[billing_webhook_events]
        BillingWebhooks --> BillingOutbox[outbox_events_billing]
    end
```

---

## 3. Detailed DDL Specifications

### Migration Wave A: Notification Service Schema

#### Table: `notification_preferences`
```sql
CREATE TABLE notification_preferences (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    sms_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    whatsapp_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    in_app_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    quiet_hours_start TIME NULL,
    quiet_hours_end TIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_notif_pref_user UNIQUE (user_id),
    CONSTRAINT fk_notif_pref_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### Table: `notification_templates`
```sql
CREATE TABLE notification_templates (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_type VARCHAR(64) NOT NULL,
    channel VARCHAR(32) NOT NULL,
    subject_template VARCHAR(255) NULL,
    body_template TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_notif_tmpl_event_channel UNIQUE (event_type, channel)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### Table: `notification_delivery_attempts`
```sql
CREATE TABLE notification_delivery_attempts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    notification_id BIGINT NOT NULL,
    channel VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    attempt_count INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 3,
    provider VARCHAR(64) NOT NULL,
    provider_message_id VARCHAR(255) NULL,
    error_message TEXT NULL,
    destination_masked VARCHAR(255) NOT NULL,
    sent_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_notif_delivery_status (status),
    CONSTRAINT fk_delivery_notification FOREIGN KEY (notification_id) REFERENCES notifications (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

#### Table: `consumed_events` (Notification Service Deduplication)
```sql
CREATE TABLE consumed_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_uuid VARCHAR(64) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    source_service VARCHAR(50) NOT NULL,
    consumer VARCHAR(50) NOT NULL DEFAULT 'notification_service',
    notification_id BIGINT NULL,
    processed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_consumed_events_uuid UNIQUE (event_uuid),
    INDEX idx_consumed_events_uuid_type (event_uuid, event_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

### Migration Wave B: Telehealth Service Schema

```sql
CREATE TABLE telehealth_sessions (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    session_uuid VARCHAR(36) NOT NULL,
    appointment_id BIGINT NOT NULL,
    patient_id BIGINT NOT NULL,
    doctor_id BIGINT NOT NULL,
    room_id VARCHAR(255) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'scheduled',
    scheduled_start_time DATETIME NOT NULL,
    actual_start_time DATETIME NULL,
    actual_end_time DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_telehealth_session_uuid UNIQUE (session_uuid),
    CONSTRAINT uq_telehealth_appointment UNIQUE (appointment_id),
    INDEX idx_telehealth_patient (patient_id),
    INDEX idx_telehealth_doctor (doctor_id),
    INDEX idx_telehealth_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE session_participants (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    role VARCHAR(30) NOT NULL,
    connection_status VARCHAR(30) NOT NULL DEFAULT 'disconnected',
    joined_at DATETIME NULL,
    left_at DATETIME NULL,
    CONSTRAINT fk_session_participant_session FOREIGN KEY (session_id) REFERENCES telehealth_sessions (id) ON DELETE CASCADE,
    INDEX idx_session_part_user (session_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE session_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    actor_id BIGINT NULL,
    metadata JSON NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_session_event_session FOREIGN KEY (session_id) REFERENCES telehealth_sessions (id) ON DELETE CASCADE,
    INDEX idx_session_events_type (session_id, event_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE telehealth_webhook_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    provider VARCHAR(50) NOT NULL,
    event_id VARCHAR(255) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    payload JSON NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'received',
    received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at DATETIME NULL,
    CONSTRAINT uq_telehealth_webhook_provider_event UNIQUE (provider, event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

### Migration Wave C: Billing Service Schema & Idempotency Key Migration

```sql
CREATE TABLE invoices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    invoice_uuid VARCHAR(36) NOT NULL,
    invoice_number VARCHAR(64) NOT NULL,
    patient_id INT NOT NULL,
    appointment_id INT NULL,
    subtotal DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    tax_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    discount_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    total_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(3) NOT NULL DEFAULT 'USD',
    status VARCHAR(30) NOT NULL DEFAULT 'issued',
    issued_at DATETIME NULL,
    due_at DATETIME NULL,
    paid_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_invoice_uuid UNIQUE (invoice_uuid),
    CONSTRAINT uq_invoice_number UNIQUE (invoice_number),
    INDEX idx_invoices_patient (patient_id),
    INDEX idx_invoices_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE invoice_items (
    id INT AUTO_INCREMENT PRIMARY KEY,
    invoice_id INT NOT NULL,
    description VARCHAR(255) NOT NULL,
    quantity DECIMAL(8,2) NOT NULL DEFAULT 1.00,
    unit_price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    tax_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    line_total DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    CONSTRAINT fk_invoice_items_invoice FOREIGN KEY (invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE payments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    payment_uuid VARCHAR(36) NOT NULL,
    invoice_id INT NOT NULL,
    patient_id INT NOT NULL,
    provider VARCHAR(50) NOT NULL DEFAULT 'mock',
    provider_transaction_id VARCHAR(255) NULL,
    amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(3) NOT NULL DEFAULT 'USD',
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    payment_method VARCHAR(50) NOT NULL DEFAULT 'credit_card',
    idempotency_key VARCHAR(128) NULL,
    initiated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_payment_uuid UNIQUE (payment_uuid),
    -- PRODUCTION SCOPED IDEMPOTENCY KEY FIX:
    -- Scoped composite uniqueness prevents cross-user key collision / key squatting
    CONSTRAINT uq_payments_patient_idempotency UNIQUE (patient_id, idempotency_key),
    INDEX idx_payments_idempotency_lookup (idempotency_key),
    INDEX idx_payments_invoice (invoice_id),
    INDEX idx_payments_patient (patient_id),
    INDEX idx_payments_status (status),
    CONSTRAINT fk_payments_invoice FOREIGN KEY (invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE refunds (
    id INT AUTO_INCREMENT PRIMARY KEY,
    payment_id INT NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    reason TEXT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    provider_refund_id VARCHAR(255) NULL,
    requested_by_id INT NULL,
    processed_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_refunds_payment (payment_id),
    CONSTRAINT fk_refunds_payment FOREIGN KEY (payment_id) REFERENCES payments (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    payment_id INT NOT NULL,
    invoice_id INT NOT NULL,
    transaction_type VARCHAR(30) NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'USD',
    status VARCHAR(30) NOT NULL,
    reference VARCHAR(255) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_transactions_payment (payment_id),
    INDEX idx_transactions_invoice (invoice_id),
    CONSTRAINT fk_transactions_payment FOREIGN KEY (payment_id) REFERENCES payments (id) ON DELETE CASCADE,
    CONSTRAINT fk_transactions_invoice FOREIGN KEY (invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE billing_webhook_events (
    id INT AUTO_INCREMENT PRIMARY KEY,
    provider VARCHAR(50) NOT NULL,
    event_id VARCHAR(255) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    payload JSON NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'received',
    received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at DATETIME NULL,
    CONSTRAINT uq_billing_webhook_provider_event UNIQUE (provider, event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

### Migration Wave D: Outbox Tables (Per Producer Service)

```sql
-- Billing Service Local Outbox
CREATE TABLE outbox_events_billing (
    id INT AUTO_INCREMENT PRIMARY KEY,
    event_uuid VARCHAR(36) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    aggregate_type VARCHAR(50) NOT NULL,
    aggregate_id VARCHAR(100) NOT NULL,
    payload JSON NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempt_count INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    next_retry_at DATETIME NULL,
    claimed_at DATETIME NULL,
    last_error TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at DATETIME NULL,
    CONSTRAINT uq_outbox_billing_uuid UNIQUE (event_uuid),
    INDEX idx_outbox_billing_status_retry (status, next_retry_at),
    INDEX idx_outbox_billing_claim (status, claimed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Telehealth Service Local Outbox
CREATE TABLE outbox_events_telehealth (
    id INT AUTO_INCREMENT PRIMARY KEY,
    event_uuid VARCHAR(36) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    aggregate_type VARCHAR(50) NOT NULL,
    aggregate_id VARCHAR(100) NOT NULL,
    payload JSON NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempt_count INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    next_retry_at DATETIME NULL,
    claimed_at DATETIME NULL,
    last_error TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at DATETIME NULL,
    CONSTRAINT uq_outbox_telehealth_uuid UNIQUE (event_uuid),
    INDEX idx_outbox_telehealth_status_retry (status, next_retry_at),
    INDEX idx_outbox_telehealth_claim (status, claimed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

## 4. Rollback Strategy & Compatibility

1. **Non-Destructive Additions:** All Wave A, B, C, and D migrations create new tables. They do not drop, alter, or mutate existing tables (`appointments`, `users`, `consultations`).
2. **Backward Compatibility:** Existing Django ORM code will not encounter schema drift because none of the existing 22 tables are altered.
3. **Rollback SQL Scripts:**
   ```sql
   -- Rollback Wave D
   DROP TABLE IF EXISTS outbox_events_telehealth;
   DROP TABLE IF EXISTS outbox_events_billing;

   -- Rollback Wave C
   DROP TABLE IF EXISTS billing_webhook_events;
   DROP TABLE IF EXISTS transactions;
   DROP TABLE IF EXISTS refunds;
   DROP TABLE IF EXISTS payments;
   DROP TABLE IF EXISTS invoice_items;
   DROP TABLE IF EXISTS invoices;

   -- Rollback Wave B
   DROP TABLE IF EXISTS telehealth_webhook_events;
   DROP TABLE IF EXISTS session_events;
   DROP TABLE IF EXISTS session_participants;
   DROP TABLE IF EXISTS telehealth_sessions;

   -- Rollback Wave A
   DROP TABLE IF EXISTS consumed_events;
   DROP TABLE IF EXISTS notification_delivery_attempts;
   DROP TABLE IF EXISTS notification_templates;
   DROP TABLE IF EXISTS notification_preferences;
   ```

---

## 5. Deployment Sequencing & Locking Risk Assessment

- **Online DDL:** MySQL 8.0+ supports `ALGORITHM=INPLACE, LOCK=NONE` for adding new tables, creating indexes, and adding foreign keys.
- **Lock Contention Risk:** **Zero**. Because all migrated tables are net-new additions, table locks on legacy active tables (`appointments`, `users`) will not occur.
- **Sequencing:**
  1. Maintenance Window Notification.
  2. Read-Only Schema State Backup (`mysqldump --no-data`).
  3. Execute Wave A $\rightarrow$ Wave B $\rightarrow$ Wave C $\rightarrow$ Wave D.
  4. Verify table row initialization and foreign keys via `information_schema.TABLES`.
  5. Deploy and start microservices.

