"""
Initial Schema Migration for Telehealth Service
Version: 0001_initial_telehealth_tables
Idempotent, non-destructive table definitions with zero cross-database physical foreign keys.
"""

VERSION = "0001_initial_telehealth_tables"

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS `telehealth_sessions` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `session_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `appointment_id` BIGINT NOT NULL UNIQUE,
        `patient_id` BIGINT NOT NULL,
        `doctor_id` BIGINT NOT NULL,
        `provider` VARCHAR(32) NOT NULL DEFAULT 'mock',
        `provider_room_id` VARCHAR(128) NULL,
        `meeting_url` VARCHAR(512) NULL,
        `status` VARCHAR(32) NOT NULL DEFAULT 'SCHEDULED',
        `scheduled_start_at` DATETIME(6) NOT NULL,
        `scheduled_end_at` DATETIME(6) NOT NULL,
        `actual_start_at` DATETIME(6) NULL,
        `actual_end_at` DATETIME(6) NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_telehealth_status` (`status`),
        INDEX `idx_telehealth_patient` (`patient_id`),
        INDEX `idx_telehealth_doctor` (`doctor_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `session_participants` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `session_id` BIGINT NOT NULL,
        `user_id` BIGINT NOT NULL,
        `participant_role` VARCHAR(32) NOT NULL,
        `joined_at` DATETIME(6) NULL,
        `left_at` DATETIME(6) NULL,
        `connection_status` VARCHAR(32) NOT NULL DEFAULT 'CONNECTED',
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        INDEX `idx_participant_session` (`session_id`),
        INDEX `idx_participant_user` (`user_id`),
        CONSTRAINT `fk_participant_session` FOREIGN KEY (`session_id`) REFERENCES `telehealth_sessions` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `session_events` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `session_id` BIGINT NOT NULL,
        `event_type` VARCHAR(64) NOT NULL,
        `payload` TEXT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        INDEX `idx_session_events_session` (`session_id`),
        CONSTRAINT `fk_events_session` FOREIGN KEY (`session_id`) REFERENCES `telehealth_sessions` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `telehealth_webhook_events` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `event_id` VARCHAR(128) NOT NULL UNIQUE,
        `provider` VARCHAR(32) NOT NULL,
        `event_type` VARCHAR(64) NOT NULL,
        `payload` TEXT NOT NULL,
        `status` VARCHAR(32) NOT NULL DEFAULT 'PENDING',
        `received_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `processed_at` DATETIME(6) NULL,
        INDEX `idx_webhook_events_status` (`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `telehealth_outbox` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `event_uuid` VARCHAR(36) NOT NULL UNIQUE,
        `session_id` BIGINT NOT NULL,
        `event_type` VARCHAR(64) NOT NULL,
        `payload` TEXT NOT NULL,
        `status` VARCHAR(32) NOT NULL DEFAULT 'PENDING',
        `attempt_count` INT NOT NULL DEFAULT 0,
        `max_attempts` INT NOT NULL DEFAULT 5,
        `next_retry_at` DATETIME(6) NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `processed_at` DATETIME(6) NULL,
        INDEX `idx_telehealth_outbox_status` (`status`, `next_retry_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]


def apply(conn):
    """Executes migration statements idempotently without dropping existing data."""
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)

