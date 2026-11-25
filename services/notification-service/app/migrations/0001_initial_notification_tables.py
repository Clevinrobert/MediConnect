"""
Initial Schema Migration for Notification Service
Version: 0001_initial_notification_tables
Idempotent, non-destructive table definitions with zero cross-database physical foreign keys.
"""

VERSION = "0001_initial_notification_tables"

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS `notifications` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `user_id` BIGINT NOT NULL,
        `title` VARCHAR(255) NOT NULL,
        `message` TEXT NOT NULL,
        `event_type` VARCHAR(64) NOT NULL,
        `resource_type` VARCHAR(64) NULL DEFAULT '',
        `resource_id` VARCHAR(64) NULL DEFAULT '',
        `is_read` TINYINT(1) NOT NULL DEFAULT 0,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `read_at` DATETIME(6) NULL,
        `deduplication_key` VARCHAR(255) NULL,
        INDEX `idx_notif_user_read` (`user_id`, `is_read`),
        INDEX `idx_notif_user_created` (`user_id`, `created_at`),
        INDEX `idx_notif_event_type` (`event_type`),
        UNIQUE KEY `uq_user_deduplication` (`user_id`, `deduplication_key`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `notification_preferences` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `user_id` BIGINT NOT NULL,
        `channel` VARCHAR(32) NOT NULL,
        `event_type` VARCHAR(64) NOT NULL DEFAULT '*',
        `is_enabled` TINYINT(1) NOT NULL DEFAULT 1,
        `email_destination` VARCHAR(255) NULL,
        `phone_destination` VARCHAR(32) NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_notif_pref_user` (`user_id`),
        INDEX `idx_notif_pref_channel` (`channel`),
        UNIQUE KEY `uq_user_channel_event` (`user_id`, `channel`, `event_type`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `notification_templates` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `name` VARCHAR(100) NOT NULL UNIQUE,
        `event_type` VARCHAR(64) NOT NULL,
        `channel` VARCHAR(32) NOT NULL DEFAULT 'in_app',
        `subject_template` VARCHAR(255) NULL,
        `body_template` TEXT NOT NULL,
        `is_active` TINYINT(1) NOT NULL DEFAULT 1,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_template_event_channel` (`event_type`, `channel`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `notification_delivery_attempts` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `notification_id` BIGINT NOT NULL,
        `channel` VARCHAR(32) NOT NULL,
        `recipient` VARCHAR(255) NOT NULL,
        `status` VARCHAR(32) NOT NULL DEFAULT 'pending',
        `provider` VARCHAR(64) NULL,
        `provider_message_id` VARCHAR(255) NULL,
        `retry_count` INT NOT NULL DEFAULT 0,
        `max_retries` INT NOT NULL DEFAULT 3,
        `next_retry_at` DATETIME(6) NULL,
        `error_message` TEXT NULL,
        `response_payload` TEXT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_delivery_status` (`status`),
        INDEX `idx_delivery_next_retry` (`next_retry_at`),
        CONSTRAINT `fk_delivery_notification` FOREIGN KEY (`notification_id`) REFERENCES `notifications` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `consumed_events` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `event_uuid` VARCHAR(64) NOT NULL UNIQUE,
        `event_type` VARCHAR(64) NOT NULL,
        `source_service` VARCHAR(64) NOT NULL,
        `consumer_name` VARCHAR(64) NOT NULL DEFAULT 'notification-service',
        `consumed_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `metadata_json` TEXT NULL,
        INDEX `idx_consumed_events_type` (`event_type`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]


def apply(conn):
    """Executes migration statements idempotently without dropping existing data."""
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)

