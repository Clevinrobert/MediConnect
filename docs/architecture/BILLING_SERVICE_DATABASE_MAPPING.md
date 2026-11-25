# Billing Service Database Mapping & DDL Specification

**Service:** Billing Service  
**Port:** 8007  
**ORM:** SQLAlchemy 2.0  
**Target Shared Database:** MySQL 8.4 (`mediconnect_db`)

---

## 1. Physical vs Logical Classification

| Table Name | State in MySQL 8.4 | Ownership Model | Notes |
|---|---|---|---|
| `users` | **Physically Exists** | Identity Service (8001) | Read-only logical mapping for validation |
| `appointments` | **Physically Exists** | Appointment Service (8003) | Read-only logical mapping for metadata |
| `invoices` | **Logical / Proposed** | Billing Service (8007) | Master invoice records with decimal aggregates |
| `invoice_items` | **Logical / Proposed** | Billing Service (8007) | Line items linked to parent invoice |
| `payments` | **Logical / Proposed** | Billing Service (8007) | Payment charges and gateway transaction IDs |
| `refunds` | **Logical / Proposed** | Billing Service (8007) | Refund records and reason tracking |
| `transactions` | **Logical / Proposed** | Billing Service (8007) | Immutable ledger of financial movements |

> [!NOTE]
> In accordance with MediConnect Phase 7 safety guidelines, no DDL has been executed against the live shared MySQL database. Unit and integration tests run entirely against isolated SQLite in-memory databases using `StaticPool`.

---

## 2. Table Specifications & Columns

### 2.1 Table: `invoices`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `invoice_uuid` | VARCHAR(36) | No | UUID4 | UNIQUE, INDEX (`ix_invoices_invoice_uuid`) |
| `invoice_number` | VARCHAR(64) | No | None | UNIQUE, INDEX (`ix_invoices_invoice_number`) |
| `patient_id` | INT | No | None | INDEX (`ix_invoices_patient_id`) |
| `appointment_id` | INT | Yes | NULL | INDEX (`ix_invoices_appointment_id`) |
| `subtotal` | NUMERIC(10, 2) | No | 0.00 | |
| `tax_amount` | NUMERIC(10, 2) | No | 0.00 | |
| `discount_amount` | NUMERIC(10, 2) | No | 0.00 | |
| `total_amount` | NUMERIC(10, 2) | No | 0.00 | |
| `currency` | VARCHAR(3) | No | 'USD' | |
| `status` | VARCHAR(30) | No | 'draft' | INDEX (`ix_invoices_status`) |
| `issued_at` | DATETIME | Yes | NULL | |
| `due_at` | DATETIME | Yes | NULL | |
| `paid_at` | DATETIME | Yes | NULL | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |
| `updated_at` | DATETIME | No | CURRENT_TIMESTAMP | ON UPDATE CURRENT_TIMESTAMP |

### 2.2 Table: `invoice_items`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `invoice_id` | INT | No | None | FK -> `invoices.id` (ON DELETE CASCADE) |
| `description` | VARCHAR(255) | No | None | |
| `quantity` | NUMERIC(10, 2) | No | 1.00 | |
| `unit_price` | NUMERIC(10, 2) | No | 0.00 | |
| `tax_amount` | NUMERIC(10, 2) | No | 0.00 | |
| `line_total` | NUMERIC(10, 2) | No | 0.00 | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |

### 2.3 Table: `payments`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `payment_uuid` | VARCHAR(36) | No | UUID4 | UNIQUE, INDEX (`ix_payments_payment_uuid`) |
| `invoice_id` | INT | No | None | FK -> `invoices.id` (ON DELETE CASCADE) |
| `patient_id` | INT | No | None | INDEX (`ix_payments_patient_id`) |
| `provider` | VARCHAR(50) | No | 'mock' | |
| `provider_transaction_id` | VARCHAR(255) | Yes | NULL | INDEX (`ix_payments_provider_transaction_id`) |
| `amount` | NUMERIC(10, 2) | No | 0.00 | |
| `currency` | VARCHAR(3) | No | 'USD' | |
| `status` | VARCHAR(30) | No | 'pending' | INDEX (`ix_payments_status`) |
| `payment_method` | VARCHAR(50) | No | 'credit_card' | |
| `idempotency_key` | VARCHAR(128) | Yes | NULL | UNIQUE, INDEX (`ix_payments_idempotency_key`) |
| `initiated_at` | DATETIME | No | CURRENT_TIMESTAMP | |
| `completed_at` | DATETIME | Yes | NULL | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |
| `updated_at` | DATETIME | No | CURRENT_TIMESTAMP | ON UPDATE CURRENT_TIMESTAMP |

### 2.4 Table: `refunds`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `refund_uuid` | VARCHAR(36) | No | UUID4 | UNIQUE, INDEX (`ix_refunds_refund_uuid`) |
| `payment_id` | INT | No | None | FK -> `payments.id` (ON DELETE CASCADE) |
| `amount` | NUMERIC(10, 2) | No | 0.00 | |
| `reason` | VARCHAR(255) | No | None | |
| `status` | VARCHAR(30) | No | 'pending' | INDEX (`ix_refunds_status`) |
| `provider_refund_id` | VARCHAR(255) | Yes | NULL | |
| `requested_by_id` | INT | Yes | NULL | |
| `processed_at` | DATETIME | Yes | NULL | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |

### 2.5 Table: `transactions`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `transaction_uuid` | VARCHAR(36) | No | UUID4 | UNIQUE, INDEX (`ix_transactions_transaction_uuid`) |
| `payment_id` | INT | Yes | NULL | FK -> `payments.id` (ON DELETE SET NULL) |
| `invoice_id` | INT | No | None | FK -> `invoices.id` (ON DELETE CASCADE) |
| `transaction_type` | VARCHAR(30) | No | None | INDEX (`ix_transactions_transaction_type`) |
| `amount` | NUMERIC(10, 2) | No | 0.00 | |
| `currency` | VARCHAR(3) | No | 'USD' | |
| `status` | VARCHAR(30) | No | 'succeeded' | INDEX (`ix_transactions_status`) |
| `reference` | VARCHAR(255) | Yes | NULL | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |

---

## 3. Ready-to-Execute DDL for Future DBA Deployment

```sql
-- MediConnect Phase 7: Billing Service Physical Tables Migration
-- Target: MySQL 8.4
-- Safe Execution Script

CREATE TABLE IF NOT EXISTS `invoices` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `invoice_uuid` VARCHAR(36) NOT NULL,
    `invoice_number` VARCHAR(64) NOT NULL,
    `patient_id` INT NOT NULL,
    `appointment_id` INT DEFAULT NULL,
    `subtotal` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `tax_amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `discount_amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `total_amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `currency` VARCHAR(3) NOT NULL DEFAULT 'USD',
    `status` VARCHAR(30) NOT NULL DEFAULT 'draft',
    `issued_at` DATETIME DEFAULT NULL,
    `due_at` DATETIME DEFAULT NULL,
    `paid_at` DATETIME DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_invoices_uuid` (`invoice_uuid`),
    UNIQUE KEY `uq_invoices_number` (`invoice_number`),
    KEY `ix_invoices_patient_id` (`patient_id`),
    KEY `ix_invoices_appointment_id` (`appointment_id`),
    KEY `ix_invoices_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `invoice_items` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `invoice_id` INT NOT NULL,
    `description` VARCHAR(255) NOT NULL,
    `quantity` NUMERIC(10, 2) NOT NULL DEFAULT 1.00,
    `unit_price` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `tax_amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `line_total` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `ix_items_invoice_id` (`invoice_id`),
    CONSTRAINT `fk_items_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `payments` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `payment_uuid` VARCHAR(36) NOT NULL,
    `invoice_id` INT NOT NULL,
    `patient_id` INT NOT NULL,
    `provider` VARCHAR(50) NOT NULL DEFAULT 'mock',
    `provider_transaction_id` VARCHAR(255) DEFAULT NULL,
    `amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `currency` VARCHAR(3) NOT NULL DEFAULT 'USD',
    `status` VARCHAR(30) NOT NULL DEFAULT 'pending',
    `payment_method` VARCHAR(50) NOT NULL DEFAULT 'credit_card',
    `idempotency_key` VARCHAR(128) DEFAULT NULL,
    `initiated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `completed_at` DATETIME DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_payments_uuid` (`payment_uuid`),
    UNIQUE KEY `uq_payments_idempotency` (`idempotency_key`),
    KEY `ix_payments_invoice_id` (`invoice_id`),
    KEY `ix_payments_patient_id` (`patient_id`),
    KEY `ix_payments_provider_tx` (`provider_transaction_id`),
    KEY `ix_payments_status` (`status`),
    CONSTRAINT `fk_payments_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `refunds` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `refund_uuid` VARCHAR(36) NOT NULL,
    `payment_id` INT NOT NULL,
    `amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `reason` VARCHAR(255) NOT NULL,
    `status` VARCHAR(30) NOT NULL DEFAULT 'pending',
    `provider_refund_id` VARCHAR(255) DEFAULT NULL,
    `requested_by_id` INT DEFAULT NULL,
    `processed_at` DATETIME DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_refunds_uuid` (`refund_uuid`),
    KEY `ix_refunds_payment_id` (`payment_id`),
    KEY `ix_refunds_status` (`status`),
    CONSTRAINT `fk_refunds_payment` FOREIGN KEY (`payment_id`) REFERENCES `payments` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `transactions` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `transaction_uuid` VARCHAR(36) NOT NULL,
    `payment_id` INT DEFAULT NULL,
    `invoice_id` INT NOT NULL,
    `transaction_type` VARCHAR(30) NOT NULL,
    `amount` NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    `currency` VARCHAR(3) NOT NULL DEFAULT 'USD',
    `status` VARCHAR(30) NOT NULL DEFAULT 'succeeded',
    `reference` VARCHAR(255) DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_transactions_uuid` (`transaction_uuid`),
    KEY `ix_transactions_payment_id` (`payment_id`),
    KEY `ix_transactions_invoice_id` (`invoice_id`),
    KEY `ix_transactions_type` (`transaction_type`),
    KEY `ix_transactions_status` (`status`),
    CONSTRAINT `fk_transactions_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_transactions_payment` FOREIGN KEY (`payment_id`) REFERENCES `payments` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

