"""
Initial Schema Migration for Clinical Service
Version: 0001_initial_clinical_tables
Non-destructive table definitions with intra-service constraints and unconstrained cross-service logical IDs.
"""

VERSION = "0001_initial_clinical_tables"

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS `consultations` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `appointment_id` BIGINT NOT NULL UNIQUE,
        `patient_id` BIGINT NOT NULL,
        `doctor_id` BIGINT NOT NULL,
        `status` VARCHAR(20) NOT NULL DEFAULT 'IN_PROGRESS',
        `chief_complaint` TEXT NULL,
        `examination_notes` TEXT NULL,
        `diagnosis` TEXT NULL,
        `treatment_plan` TEXT NULL,
        `started_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `completed_at` DATETIME(6) NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `consultatio_doctor__fd2d75_idx` (`doctor_id`, `status`),
        INDEX `consultatio_patient_45acff_idx` (`patient_id`, `status`),
        INDEX `consultatio_status_8d0655_idx` (`status`, `completed_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `consultation_amendments` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `consultation_id` BIGINT NOT NULL,
        `amendment_notes` TEXT NOT NULL,
        `reason` VARCHAR(255) NOT NULL DEFAULT '',
        `amended_by_id` BIGINT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        INDEX `idx_consultation_amendments_consultation_id` (`consultation_id`),
        CONSTRAINT `fk_amendments_consultation` FOREIGN KEY (`consultation_id`) REFERENCES `consultations` (`id`) ON DELETE RESTRICT
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `prescriptions` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `consultation_id` BIGINT NOT NULL,
        `patient_id` BIGINT NOT NULL,
        `doctor_id` BIGINT NOT NULL,
        `prescription_number` VARCHAR(64) NOT NULL UNIQUE,
        `status` VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
        `clinical_notes` TEXT NULL,
        `issued_at` DATETIME(6) NULL,
        `cancellation_reason` TEXT NULL,
        `cancelled_at` DATETIME(6) NULL,
        `cancelled_by_id` BIGINT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
        INDEX `prescriptio_patient_e097dd_idx` (`patient_id`, `status`),
        INDEX `prescriptio_doctor__104814_idx` (`doctor_id`, `status`),
        INDEX `prescriptio_consult_5c1696_idx` (`consultation_id`, `status`),
        CONSTRAINT `fk_prescriptions_consultation` FOREIGN KEY (`consultation_id`) REFERENCES `consultations` (`id`) ON DELETE RESTRICT
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `prescription_items` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `prescription_id` BIGINT NOT NULL,
        `medication_name` VARCHAR(255) NOT NULL,
        `dosage` VARCHAR(100) NOT NULL,
        `frequency` VARCHAR(100) NOT NULL,
        `duration` VARCHAR(100) NOT NULL,
        `instructions` TEXT NULL,
        `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        INDEX `idx_prescription_items_prescription_id` (`prescription_id`),
        CONSTRAINT `fk_items_prescription` FOREIGN KEY (`prescription_id`) REFERENCES `prescriptions` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `prescription_documents` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `prescription_id` BIGINT NOT NULL UNIQUE,
        `file_path` VARCHAR(512) NOT NULL,
        `file_size` INT NOT NULL,
        `sha256_hash` VARCHAR(64) NOT NULL,
        `generated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        CONSTRAINT `fk_documents_prescription` FOREIGN KEY (`prescription_id`) REFERENCES `prescriptions` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS `clinical_audit_logs` (
        `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
        `actor_id` BIGINT NULL,
        `actor_username` VARCHAR(150) NOT NULL DEFAULT '',
        `actor_role` VARCHAR(50) NOT NULL DEFAULT '',
        `action` VARCHAR(64) NOT NULL,
        `resource_type` VARCHAR(64) NOT NULL,
        `resource_id` VARCHAR(128) NOT NULL,
        `patient_id` BIGINT NULL,
        `ip_address` VARCHAR(39) NULL,
        `timestamp` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
        `outcome` VARCHAR(20) NOT NULL DEFAULT 'SUCCESS',
        `metadata` JSON NOT NULL,
        INDEX `clinical_au_resourc_5786af_idx` (`resource_type`, `resource_id`),
        INDEX `clinical_au_actor_i_9cbffb_idx` (`actor_id`, `action`),
        INDEX `clinical_au_patient_f405e4_idx` (`patient_id`, `timestamp`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]


def apply(conn):
    """Executes migration statements idempotently without dropping existing data."""
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)

