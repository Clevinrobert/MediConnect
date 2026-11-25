# Notification Service API Reference

**Service:** Notification Service  
**Port:** 8005  
**Base URL:** `http://localhost:8005/api/v1`  
**Authentication:**
- Public endpoints: `/health`, `/ready`
- User/Admin endpoints: `Authorization: Bearer <HMAC-SHA256 Token>`
- Internal M2M endpoints: `X-Internal-Service-Key: <Key>`

---

## 1. System & Health Endpoints

### `GET /health`
Liveness check returning service status.

**Response (200 OK):**
```json
{
  "status": "ok",
  "service": "notification-service",
  "timestamp": "2026-11-23T20:25:42.123456+00:00"
}
```

### `GET /ready`
Readiness check validating database connectivity without executing DDL.

**Response (200 OK):**
```json
{
  "status": "ready",
  "service": "notification-service",
  "database": {
    "connected": true,
    "message": "Database connection verified successfully",
    "info": {
      "engine": "MySQL",
      "host": "127.0.0.1",
      "port": 3306,
      "database": "mediconnect"
    }
  }
}
```

---

## 2. In-App Notifications API

### `GET /api/v1/notifications`
List notifications for authenticated caller with pagination and filtering.

**Query Parameters:**
- `is_read` (optional boolean): Filter by read status.
- `event_type` (optional string): Filter by event classification.
- `limit` (integer, default 50, max 100): Page size.
- `offset` (integer, default 0): Pagination offset.

**Response (200 OK):**
```json
{
  "items": [
    {
      "id": 101,
      "user_id": 1,
      "title": "Appointment Confirmed",
      "message": "Your appointment scheduled for 2026-12-01 at 10:00 AM has been confirmed.",
      "event_type": "APPOINTMENT_BOOKED",
      "resource_type": "appointment",
      "resource_id": "45",
      "is_read": false,
      "created_at": "2026-11-23T20:10:00Z",
      "read_at": null,
      "deduplication_key": "booking-45"
    }
  ],
  "total": 1,
  "unread_count": 1,
  "limit": 50,
  "offset": 0
}
```

### `GET /api/v1/notifications/unread-count`
Get count of unread notifications for the caller.

**Response (200 OK):**
```json
{
  "unread_count": 1
}
```

### `GET /api/v1/notifications/{id}`
Retrieve a single notification. Enforces recipient isolation (only recipient or admin can view).

### `PATCH /api/v1/notifications/{id}/read`
Mark a notification as read.

**Response (200 OK):**
```json
{
  "id": 101,
  "is_read": true,
  "read_at": "2026-11-23T20:25:00Z"
}
```

### `PATCH /api/v1/notifications/read-all`
Mark all unread notifications as read for current user.

**Response (200 OK):**
```json
{
  "marked_count": 4
}
```

### `DELETE /api/v1/notifications/{id}`
Delete a notification. Returns `204 No Content`.

---

## 3. Notification Preferences API

### `GET /api/v1/preferences`
Retrieve all delivery preferences for authenticated user.

### `PUT /api/v1/preferences`
Update or create a preference entry.

**Request Body:**
```json
{
  "channel": "email",
  "event_type": "*",
  "is_enabled": true,
  "email_destination": "user@example.com"
}
```

---

## 4. Notification Templates API (Admin Only)

- `GET /api/v1/templates`: List active templates.
- `POST /api/v1/templates`: Create new template.
- `GET /api/v1/templates/{id}`: Get template by ID.
- `PUT /api/v1/templates/{id}`: Update template.
- `POST /api/v1/templates/render`: Test render template with safe sanitization.

---

## 5. Internal M2M Event Ingestion API

### `POST /api/v1/internal/events`
Ingest domain events from peer microservices. Protected by `X-Internal-Service-Key`.

**Request Body:**
```json
{
  "event_type": "APPOINTMENT_BOOKED",
  "user_id": 1,
  "title": null,
  "message": null,
  "resource_type": "appointment",
  "resource_id": "105",
  "deduplication_key": "appt-105-booked",
  "channels": ["in_app", "email"],
  "recipient_email": "patient@example.com",
  "payload": {
    "patient_name": "Jane Doe",
    "appointment_date": "2026-12-05",
    "appointment_time": "14:30"
  }
}
```

**Response (202 Accepted):**
```json
{
  "status": "accepted",
  "notification_id": 102,
  "deduplicated": false,
  "dispatched_channels": ["in_app", "email"],
  "message": "Event accepted and dispatched"
}
```

