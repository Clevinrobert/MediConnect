"""
Add Appointment Status Synchronization Outbox Table
Version: 0002_add_appointment_status_sync_outbox
Provisions transactional outbox table for reliable cross-service status synchronization.
"""

VERSION = "0002_add_appointment_status_sync_outbox"

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS `appointment_status_sync_outbox` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `outbox_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `appointment_id` BIGINT NOT NULL,
        `consultation_id` BIGINT NOT NULL,
        `target_status` VARCHAR(32) NOT NULL,
        `doctor_id` BIGINT NOT NULL,
        `status` VARCHAR(20) NOT NULL DEFAULT 'PENDING',
        `attempt_count` INT NOT NULL DEFAULT 0,
        `max_attempts` INT NOT NULL DEFAULT 5,
        `next_retry_at` DATETIME NULL,
        `claimed_at` DATETIME NULL,
        `last_error` TEXT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `processed_at` DATETIME(6) NULL,
        INDEX `idx_outbox_status_retry` (`status`, `next_retry_at`),
        INDEX `idx_outbox_appt_consult` (`appointment_id`, `consultation_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]


def apply(conn):
    """Applies outbox table schema."""
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)

