"""
Initial Schema Migration for Billing Service
Version: 0001_initial_billing_tables
Idempotent, non-destructive table definitions with zero cross-database physical foreign keys.
"""

VERSION = "0001_initial_billing_tables"

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS `invoices` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `invoice_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `invoice_number` VARCHAR(64) NOT NULL UNIQUE,
        `patient_id` INT NOT NULL,
        `appointment_id` INT NULL,
        `subtotal` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `tax_amount` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `discount_amount` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `total_amount` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `currency` VARCHAR(3) NOT NULL DEFAULT 'USD',
        `status` VARCHAR(30) NOT NULL DEFAULT 'issued',
        `issued_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `due_at` DATETIME NULL,
        `paid_at` DATETIME NULL,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX `idx_invoices_patient` (`patient_id`),
        INDEX `idx_invoices_appointment` (`appointment_id`),
        INDEX `idx_invoices_status` (`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `invoice_items` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `invoice_id` INT NOT NULL,
        `description` VARCHAR(255) NOT NULL,
        `quantity` DECIMAL(10,2) NOT NULL DEFAULT 1.00,
        `unit_price` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `tax_amount` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `line_total` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX `idx_items_invoice` (`invoice_id`),
        CONSTRAINT `fk_items_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `payments` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `payment_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `invoice_id` INT NOT NULL,
        `patient_id` INT NOT NULL,
        `provider` VARCHAR(50) NOT NULL DEFAULT 'mock',
        `provider_transaction_id` VARCHAR(255) NULL,
        `amount` DECIMAL(10,2) NOT NULL,
        `currency` VARCHAR(3) NOT NULL DEFAULT 'USD',
        `status` VARCHAR(30) NOT NULL DEFAULT 'pending',
        `payment_method` VARCHAR(50) NOT NULL DEFAULT 'card',
        `idempotency_key` VARCHAR(128) NOT NULL UNIQUE,
        `initiated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `completed_at` DATETIME NULL,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX `idx_payments_invoice` (`invoice_id`),
        INDEX `idx_payments_patient` (`patient_id`),
        INDEX `idx_payments_status` (`status`),
        CONSTRAINT `fk_payments_invoice` FOREIGN KEY (`invoice_id`) REFERENCES `invoices` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `refunds` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `refund_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `payment_id` INT NOT NULL,
        `amount` DECIMAL(10,2) NOT NULL,
        `reason` VARCHAR(255) NOT NULL,
        `status` VARCHAR(30) NOT NULL DEFAULT 'completed',
        `provider_refund_id` VARCHAR(255) NULL,
        `requested_by_id` INT NULL,
        `processed_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX `idx_refunds_payment` (`payment_id`),
        CONSTRAINT `fk_refunds_payment` FOREIGN KEY (`payment_id`) REFERENCES `payments` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `transactions` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `transaction_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `payment_id` INT NULL,
        `invoice_id` INT NULL,
        `transaction_type` VARCHAR(30) NOT NULL,
        `amount` DECIMAL(10,2) NOT NULL,
        `currency` VARCHAR(3) NOT NULL DEFAULT 'USD',
        `status` VARCHAR(30) NOT NULL,
        `reference` VARCHAR(255) NULL,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX `idx_tx_payment` (`payment_id`),
        INDEX `idx_tx_invoice` (`invoice_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `billing_webhook_events` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `event_id` VARCHAR(128) NOT NULL UNIQUE,
        `provider` VARCHAR(50) NOT NULL DEFAULT 'mock',
        `event_type` VARCHAR(64) NOT NULL,
        `payload_json` TEXT NOT NULL,
        `processing_status` VARCHAR(32) NOT NULL DEFAULT 'processed',
        `error_message` VARCHAR(512) NULL,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `processed_at` DATETIME NULL,
        INDEX `idx_webhook_status` (`processing_status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `outbox_events` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `event_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `event_type` VARCHAR(100) NOT NULL,
        `aggregate_type` VARCHAR(50) NOT NULL,
        `aggregate_id` VARCHAR(100) NOT NULL,
        `payload` JSON NOT NULL,
        `status` VARCHAR(20) NOT NULL DEFAULT 'pending',
        `attempt_count` INT NOT NULL DEFAULT 0,
        `max_attempts` INT NOT NULL DEFAULT 5,
        `next_retry_at` DATETIME NULL,
        `claimed_at` DATETIME NULL,
        `last_error` TEXT NULL,
        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        `processed_at` DATETIME NULL,
        INDEX `idx_outbox_billing_status_retry` (`status`, `next_retry_at`),
        INDEX `idx_outbox_billing_claim` (`status`, `claimed_at`),
        INDEX `idx_outbox_billing_type` (`event_type`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]

def apply(conn):
    """Executes migration statements idempotently without dropping existing data."""
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)

