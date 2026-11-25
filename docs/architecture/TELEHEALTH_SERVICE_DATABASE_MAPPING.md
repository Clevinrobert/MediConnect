# Telehealth Service Database Mapping & DDL Specification

**Service:** Telehealth Service  
**Port:** 8006  
**ORM:** SQLAlchemy 2.0  
**Target Shared Database:** MySQL 8.4 (`mediconnect_db`)

---

## 1. Physical vs Logical Classification

| Table Name | State in MySQL 8.4 | Ownership Model | Notes |
|---|---|---|---|
| `users` | **Physically Exists** | Identity Service (8001) | Read-only logical mapping for validation |
| `appointments` | **Physically Exists** | Appointment Service (8003) | Read-only logical mapping for metadata |
| `telehealth_sessions` | **Logical / Proposed** | Telehealth Service (8006) | Session record mapped to appointment |
| `session_participants` | **Logical / Proposed** | Telehealth Service (8006) | Authorized callers and join metadata |
| `session_events` | **Logical / Proposed** | Telehealth Service (8006) | Immutable event log for room lifecycle |

> [!NOTE]
> In accordance with MediConnect Phase 7 safety guidelines, no DDL has been executed against the live shared MySQL database. Unit and integration tests run entirely against isolated SQLite in-memory databases using `StaticPool`.

---

## 2. Table Specifications & Columns

### 2.1 Table: `telehealth_sessions`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `session_uuid` | VARCHAR(36) | No | UUID4 | UNIQUE, INDEX (`ix_telehealth_sessions_session_uuid`) |
| `appointment_id` | INT | No | None | INDEX (`ix_telehealth_sessions_appointment_id`) |
| `room_name` | VARCHAR(255) | No | None | UNIQUE (`ix_telehealth_sessions_room_name`) |
| `room_url` | VARCHAR(1024) | Yes | NULL | |
| `provider` | VARCHAR(50) | No | 'mock' | INDEX (`ix_telehealth_sessions_provider`) |
| `provider_room_id` | VARCHAR(255) | Yes | NULL | |
| `status` | VARCHAR(30) | No | 'scheduled' | INDEX (`ix_telehealth_sessions_status`) |
| `scheduled_start` | DATETIME | Yes | NULL | |
| `started_at` | DATETIME | Yes | NULL | |
| `ended_at` | DATETIME | Yes | NULL | |
| `duration_seconds` | INT | Yes | NULL | |
| `metadata_json` | TEXT | Yes | NULL | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |
| `updated_at` | DATETIME | No | CURRENT_TIMESTAMP | ON UPDATE CURRENT_TIMESTAMP |

### 2.2 Table: `session_participants`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `session_id` | INT | No | None | FK -> `telehealth_sessions.id` (ON DELETE CASCADE) |
| `user_id` | INT | No | None | INDEX (`ix_session_participants_user_id`) |
| `role` | VARCHAR(30) | No | None | Enum: `doctor`, `patient`, `nurse`, `guest` |
| `status` | VARCHAR(30) | No | 'invited' | Enum: `invited`, `joined`, `left`, `declined` |
| `joined_at` | DATETIME | Yes | NULL | |
| `left_at` | DATETIME | Yes | NULL | |
| `device_info` | VARCHAR(255) | Yes | NULL | |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | |

### 2.3 Table: `session_events`

| Column | Type | Nullable | Default | Constraints / Indexes |
|---|---|---|---|---|
| `id` | INT | No | AUTO_INCREMENT | PRIMARY KEY |
| `session_id` | INT | No | None | FK -> `telehealth_sessions.id` (ON DELETE CASCADE) |
| `event_type` | VARCHAR(50) | No | None | INDEX (`ix_session_events_event_type`) |
| `event_data` | TEXT | Yes | NULL | Structured JSON metadata |
| `created_at` | DATETIME | No | CURRENT_TIMESTAMP | INDEX (`ix_session_events_created_at`) |

---

## 3. Ready-to-Execute DDL for Future DBA Deployment

```sql
-- MediConnect Phase 7: Telehealth Service Physical Tables Migration
-- Target: MySQL 8.4
-- Safe Execution Script

CREATE TABLE IF NOT EXISTS `telehealth_sessions` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `session_uuid` VARCHAR(36) NOT NULL,
    `appointment_id` INT NOT NULL,
    `room_name` VARCHAR(255) NOT NULL,
    `room_url` VARCHAR(1024) DEFAULT NULL,
    `provider` VARCHAR(50) NOT NULL DEFAULT 'mock',
    `provider_room_id` VARCHAR(255) DEFAULT NULL,
    `status` VARCHAR(30) NOT NULL DEFAULT 'scheduled',
    `scheduled_start` DATETIME DEFAULT NULL,
    `started_at` DATETIME DEFAULT NULL,
    `ended_at` DATETIME DEFAULT NULL,
    `duration_seconds` INT DEFAULT NULL,
    `metadata_json` TEXT DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_telehealth_session_uuid` (`session_uuid`),
    UNIQUE KEY `uq_telehealth_room_name` (`room_name`),
    KEY `ix_telehealth_appointment_id` (`appointment_id`),
    KEY `ix_telehealth_status` (`status`),
    KEY `ix_telehealth_provider` (`provider`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `session_participants` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `session_id` INT NOT NULL,
    `user_id` INT NOT NULL,
    `role` VARCHAR(30) NOT NULL,
    `status` VARCHAR(30) NOT NULL DEFAULT 'invited',
    `joined_at` DATETIME DEFAULT NULL,
    `left_at` DATETIME DEFAULT NULL,
    `device_info` VARCHAR(255) DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `ix_participant_session_id` (`session_id`),
    KEY `ix_participant_user_id` (`user_id`),
    CONSTRAINT `fk_participant_session` FOREIGN KEY (`session_id`) REFERENCES `telehealth_sessions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `session_events` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `session_id` INT NOT NULL,
    `event_type` VARCHAR(50) NOT NULL,
    `event_data` TEXT DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `ix_event_session_id` (`session_id`),
    KEY `ix_event_event_type` (`event_type`),
    KEY `ix_event_created_at` (`created_at`),
    CONSTRAINT `fk_event_session` FOREIGN KEY (`session_id`) REFERENCES `telehealth_sessions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

