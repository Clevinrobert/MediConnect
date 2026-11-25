"""
Initial Schema Migration for Appointment Service
Version: 0001_initial_appointment_tables
Idempotent, non-destructive table definitions with zero cross-database physical foreign keys.
"""

VERSION = "0001_initial_appointment_tables"

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS `doctor_schedules` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `doctor_id` BIGINT NOT NULL,
        `weekday` SMALLINT NOT NULL,
        `start_time` TIME NOT NULL,
        `end_time` TIME NOT NULL,
        `slot_duration_minutes` INT NOT NULL DEFAULT 30,
        `effective_from` DATE NULL,
        `effective_until` DATE NULL,
        `is_active` TINYINT(1) NOT NULL DEFAULT 1,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_doc_sched_lookup` (`doctor_id`, `weekday`, `is_active`),
        INDEX `idx_doc_sched_weekday` (`weekday`),
        INDEX `idx_doc_sched_times` (`start_time`, `end_time`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `doctor_breaks` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `doctor_id` BIGINT NOT NULL,
        `weekday` SMALLINT NULL,
        `start_time` TIME NOT NULL,
        `end_time` TIME NOT NULL,
        `description` VARCHAR(100) NOT NULL DEFAULT 'Lunch Break',
        `effective_from` DATE NULL,
        `effective_until` DATE NULL,
        `is_active` TINYINT(1) NOT NULL DEFAULT 1,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_doc_breaks_lookup` (`doctor_id`, `is_active`),
        INDEX `idx_doc_breaks_weekday` (`weekday`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `doctor_holidays` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `doctor_id` BIGINT NULL,
        `holiday_date` DATE NOT NULL,
        `description` VARCHAR(255) NOT NULL DEFAULT 'Annual Leave / Public Holiday',
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        UNIQUE KEY `uniq_doctor_holiday` (`doctor_id`, `holiday_date`),
        INDEX `idx_doc_holidays_date` (`holiday_date`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `doctor_unavailable_periods` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `doctor_id` BIGINT NOT NULL,
        `start_datetime` DATETIME(6) NOT NULL,
        `end_datetime` DATETIME(6) NOT NULL,
        `reason` VARCHAR(255) NOT NULL DEFAULT '',
        `created_by_id` BIGINT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        INDEX `idx_doc_unavail_range` (`doctor_id`, `start_datetime`, `end_datetime`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `appointments` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `patient_id` BIGINT NOT NULL,
        `doctor_id` BIGINT NOT NULL,
        `appointment_date` DATE NOT NULL,
        `start_time` TIME NOT NULL,
        `end_time` TIME NOT NULL,
        `appointment_type` VARCHAR(20) NOT NULL DEFAULT 'IN_PERSON',
        `status` VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED',
        `reason_for_visit` TEXT NULL,
        `cancellation_reason` TEXT NULL,
        `cancelled_by_id` BIGINT NULL,
        `cancelled_at` DATETIME(6) NULL,
        `created_by_id` BIGINT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `idx_appointments_doc_date_stat` (`doctor_id`, `appointment_date`, `status`),
        INDEX `idx_appointments_patient_stat` (`patient_id`, `status`),
        INDEX `idx_appointments_date_stat` (`appointment_date`, `status`),
        INDEX `idx_appointments_times` (`start_time`, `end_time`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `clinical_audit_logs` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `actor_id` BIGINT NULL,
        `actor_username` VARCHAR(150) NOT NULL DEFAULT 'anonymous',
        `actor_role` VARCHAR(50) NOT NULL DEFAULT 'UNKNOWN',
        `action` VARCHAR(64) NOT NULL,
        `resource_type` VARCHAR(64) NOT NULL,
        `resource_id` VARCHAR(128) NOT NULL,
        `patient_id` BIGINT NULL,
        `ip_address` VARCHAR(45) NULL,
        `outcome` VARCHAR(20) NOT NULL DEFAULT 'SUCCESS',
        `metadata_json` TEXT NOT NULL,
        `timestamp` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        INDEX `idx_audit_resource` (`resource_type`, `resource_id`),
        INDEX `idx_audit_actor` (`actor_id`, `action`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]


def apply(conn):
    """Executes migration statements idempotently without dropping existing data."""
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)

