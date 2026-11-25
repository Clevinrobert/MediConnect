# Notification Service Database Mapping Specification

**Service:** Notification Service  
**Phase:** 7A  
**Database:** Transitional Shared MySQL 8.4 (`mediconnect`)  
**ORM:** SQLAlchemy 2.0  

---

## 1. Table Ownership Matrix

| Table Name | Owner Service | Ownership Classification | Migration Origin |
|---|---|---|---|
| `notifications` | Notification Service | **Physical Owner (Read/Write)** | `0006_add_notification_model.py` |
| `notification_preferences` | Notification Service | **Logical Owner (Read/Write)** | Notification Service ORM |
| `notification_templates` | Notification Service | **Logical Owner (Read/Write)** | Notification Service ORM |
| `notification_delivery_attempts` | Notification Service | **Logical Owner (Read/Write)** | Notification Service ORM |
| `users` | Identity Service | **Read-Only Stub (External)** | Monolith / Identity Service |

---

## 2. Table Schemas and Constraints

### 2.1 Table: `notifications`
Matches Django `core.models.Notification` with exact byte-for-byte schema parity:

| Column | Type | Nullable | Constraints / Index | Description |
|---|---|---|---|---|
| `id` | BigInteger / PK | No | Auto-increment PK | Unique notification identifier |
| `user_id` | BigInteger | No | Index, FK to `users.id` | Target recipient user |
| `title` | Varchar(255) | No | None | Notification title / subject |
| `message` | LongText / Text | No | None | Notification message content |
| `event_type` | Varchar(64) | No | Index | Event classification (e.g. `APPOINTMENT_BOOKED`) |
| `resource_type` | Varchar(64) | Yes | None | Associated resource type (`appointment`, `prescription`) |
| `resource_id` | Varchar(64) | Yes | None | Associated resource identifier |
| `is_read` | Boolean | No | Index, Default `False` | In-app read status |
| `created_at` | DateTime(tz=True) | No | Index, Server default `NOW()` | Timestamp created |
| `read_at` | DateTime(tz=True) | Yes | None | Timestamp read by user |
| `deduplication_key` | Varchar(255) | Yes | Unique with `user_id` | Idempotency deduplication key |

**Composite Constraints & Indexes:**
- `UniqueConstraint("user_id", "deduplication_key", name="unique_user_deduplication_key")`
- `Index("idx_notification_user_is_read", "user_id", "is_read")`
- `Index("idx_notification_user_created", "user_id", "created_at")`

---

### 2.2 Table: `notification_preferences`
Provides per-user channel opt-in/opt-out configuration:

| Column | Type | Nullable | Constraints / Index | Description |
|---|---|---|---|---|
| `id` | BigInteger / PK | No | Auto-increment PK | Primary key |
| `user_id` | BigInteger | No | Index, FK to `users.id` | Target user |
| `channel` | Varchar(32) | No | Index | Delivery channel (`in_app`, `email`, `sms`, `whatsapp`) |
| `event_type` | Varchar(64) | No | Default `*` | Event type or wildcard `*` |
| `is_enabled` | Boolean | No | Default `True` | Channel active status |
| `email_destination`| Varchar(255) | Yes | None | Custom override email address |
| `phone_destination`| Varchar(32) | Yes | None | Custom override phone number |
| `created_at` | DateTime(tz=True) | No | Server default `NOW()` | Creation timestamp |
| `updated_at` | DateTime(tz=True) | No | Server default `NOW()` | Modification timestamp |

**Composite Constraints:**
- `UniqueConstraint("user_id", "channel", "event_type", name="uq_user_channel_event")`

---

### 2.3 Table: `notification_templates`
Stores safe, parameter-substitutable templates:

| Column | Type | Nullable | Constraints / Index | Description |
|---|---|---|---|---|
| `id` | BigInteger / PK | No | Auto-increment PK | Primary key |
| `name` | Varchar(100) | No | Unique index | Unique template name |
| `event_type` | Varchar(64) | No | Index | Triggering event classification |
| `channel` | Varchar(32) | No | Default `in_app` | Delivery channel |
| `subject_template` | Varchar(255) | Yes | None | Subject format string |
| `body_template` | Text | No | None | Body format string with `{var}` tokens |
| `is_active` | Boolean | No | Default `True` | Active status |
| `created_at` | DateTime(tz=True) | No | Server default `NOW()` | Creation timestamp |
| `updated_at` | DateTime(tz=True) | No | Server default `NOW()` | Modification timestamp |

**Indexes:**
- `Index("idx_template_event_channel", "event_type", "channel")`

---

### 2.4 Table: `notification_delivery_attempts`
Maintains delivery audit trail and retry tracking:

| Column | Type | Nullable | Constraints / Index | Description |
|---|---|---|---|---|
| `id` | BigInteger / PK | No | Auto-increment PK | Primary key |
| `notification_id` | BigInteger | No | Index, FK to `notifications.id` | Associated notification |
| `channel` | Varchar(32) | No | None | Channel attempted |
| `recipient` | Varchar(255) | No | None | Recipient address/phone |
| `status` | Varchar(32) | No | Index, Default `pending` | `pending`, `sending`, `sent`, `failed`, `dead_letter` |
| `provider` | Varchar(64) | Yes | None | Provider backend name |
| `provider_message_id` | Varchar(255) | Yes | None | Message ID from provider |
| `retry_count` | Integer | No | Default `0` | Number of retries performed |
| `max_retries` | Integer | No | Default `3` | Maximum allowed retries |
| `next_retry_at` | DateTime(tz=True) | Yes | Index | Scheduled retry timestamp |
| `error_message` | Text | Yes | None | Failure details |
| `response_payload`| Text | Yes | None | Raw response JSON |
| `created_at` | DateTime(tz=True) | No | Server default `NOW()` | Creation timestamp |
| `updated_at` | DateTime(tz=True) | No | Server default `NOW()` | Modification timestamp |

**Indexes:**
- `Index("idx_delivery_status_next_retry", "status", "next_retry_at")`

