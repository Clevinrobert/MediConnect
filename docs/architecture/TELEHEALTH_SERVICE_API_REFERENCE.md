# Telehealth Service API Reference

**Base URL:** `http://localhost:8006`  
**API Prefix:** `/api/v1`  
**Authentication:** Bearer JWT in `Authorization` header, or `X-Internal-Service-Key` for service-to-service calls.

---

## 1. Health Endpoints

### 1.1 `GET /health`
Liveness probe.
- **Auth Required:** None
- **Response 200:**
```json
{
  "status": "ok",
  "service": "telehealth-service",
  "version": "1.0.0"
}
```

### 1.2 `GET /health/ready`
Readiness probe checking database connectivity.
- **Auth Required:** None
- **Response 200:**
```json
{
  "status": "ready",
  "service": "telehealth-service",
  "database": "connected"
}
```

---

## 2. Session Management Endpoints

### 2.1 `POST /api/v1/sessions`
Create or retrieve an existing virtual consultation session for an appointment.
- **Auth Required:** Bearer Token (Doctor or Admin role)
- **Request Body:**
```json
{
  "appointment_id": 105,
  "scheduled_start": "2026-11-24T10:00:00Z"
}
```
- **Validation:** Calls Appointment Service (`GET /api/v1/internal/appointments/{appointment_id}`) using `X-Internal-Service-Key`. Verifies appointment is not cancelled or completed.
- **Idempotency:** If a session already exists for `appointment_id`, returns the existing session record.
- **Response 201 Created / 200 OK:**
```json
{
  "id": 1,
  "session_uuid": "f2a89cb3-3db6-4448-b4b1-df41b99a6cf6",
  "appointment_id": 105,
  "room_name": "mediconnect-appt-105-a82f",
  "room_url": "https://telehealth.mediconnect.local/rooms/mediconnect-appt-105-a82f",
  "provider": "mock",
  "status": "scheduled",
  "scheduled_start": "2026-11-24T10:00:00Z",
  "started_at": null,
  "ended_at": null,
  "duration_seconds": null,
  "participants": [
    {
      "id": 1,
      "session_id": 1,
      "user_id": 10,
      "role": "doctor",
      "status": "invited"
    },
    {
      "id": 2,
      "session_id": 1,
      "user_id": 25,
      "role": "patient",
      "status": "invited"
    }
  ]
}
```

### 2.2 `GET /api/v1/sessions/{session_id}`
Retrieve session details and participants.
- **Auth Required:** Bearer Token (Authorized Participant or Admin)
- **Response 200:** Session detail object.
- **Response 403:** Forbidden if user is neither participant nor admin.
- **Response 404:** Session not found.

### 2.3 `POST /api/v1/sessions/{session_id}/start`
Transition session to `active` state and record `started_at` timestamp.
- **Auth Required:** Bearer Token (Doctor or Admin)
- **Response 200:**
```json
{
  "status": "active",
  "started_at": "2026-11-24T10:02:15Z"
}
```

### 2.4 `POST /api/v1/sessions/{session_id}/end`
Conclude consultation session and set status to `completed`.
- **Auth Required:** Bearer Token (Doctor or Admin)
- **Response 200:**
```json
{
  "status": "completed",
  "ended_at": "2026-11-24T10:35:10Z",
  "duration_seconds": 1975
}
```

### 2.5 `POST /api/v1/sessions/{session_id}/cancel`
Cancel an unstarted consultation session.
- **Auth Required:** Bearer Token (Doctor or Admin)
- **Response 200:**
```json
{
  "status": "cancelled"
}
```

---

## 3. Participant Tokens & Events

### 3.1 `POST /api/v1/sessions/{session_id}/token`
Generate a short-lived room access token for an authenticated participant.
- **Auth Required:** Bearer Token
- **Authorization Rule:** User ID in JWT must match a registered participant for this session (or be an admin).
- **Response 200:**
```json
{
  "token": "mock-token.mediconnect-appt-105-a82f.user-25.doctor.1732400000.e3b0c442...",
  "room_name": "mediconnect-appt-105-a82f",
  "expires_in_seconds": 3600
}
```

### 3.2 `GET /api/v1/sessions/{session_id}/events`
Retrieve immutable audit telemetry for the session.
- **Auth Required:** Bearer Token (Doctor or Admin)
- **Response 200:** Array of `SessionEvent` objects.

---

## 4. Provider Webhooks

### 4.1 `POST /api/v1/webhooks/telehealth`
Ingest real-time room events from external provider (Twilio, WebRTC server, etc.).
- **Auth Required:** `X-Webhook-Signature` header matching HMAC-SHA256 signature.
- **Request Body:**
```json
{
  "event": "participant-joined",
  "room_name": "mediconnect-appt-105-a82f",
  "participant_identity": "user-25",
  "timestamp": "2026-11-24T10:02:18Z"
}
```
- **Response 200:**
```json
{
  "received": true
}
```
- **Response 401:** Invalid webhook signature.

