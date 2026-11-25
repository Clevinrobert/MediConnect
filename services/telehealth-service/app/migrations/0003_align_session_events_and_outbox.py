"""
Schema Migration for Telehealth Service: align session_events and outbox_events.
Version: 0003_align_session_events_and_outbox
"""

VERSION = "0003_align_session_events_and_outbox"


def apply(conn):
    cur = conn.cursor()
    columns_to_add = [
        ("actor_id", "BIGINT NOT NULL DEFAULT 0"),
        ("event_timestamp", "DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)"),
        ("event_metadata", "TEXT NULL"),
    ]
    for col, col_def in columns_to_add:
        cur.execute(
            f"SELECT COUNT(*) FROM information_schema.columns "
            f"WHERE table_schema=DATABASE() AND table_name='session_events' AND column_name='{col}'"
        )
        if cur.fetchone()[0] == 0:
            cur.execute(f"ALTER TABLE `session_events` ADD COLUMN `{col}` {col_def}")

    # Create outbox_events table matching OutboxEvent model
    cur.execute("""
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
        INDEX `idx_outbox_telehealth_type` (`event_type`),
        INDEX `idx_outbox_telehealth_agg` (`aggregate_type`, `aggregate_id`),
        INDEX `idx_outbox_telehealth_status_retry` (`status`, `next_retry_at`),
        INDEX `idx_outbox_telehealth_claim` (`status`, `claimed_at`),
        INDEX `idx_outbox_telehealth_created` (`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """)
