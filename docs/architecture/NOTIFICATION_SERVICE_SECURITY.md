# Notification Service Security and RBAC Specification

**Service:** Notification Service  
**Phase:** 7A  

---

## 1. Authentication Mechanisms

### 1.1 End-User Authentication (JWT HMAC-SHA256)
- Users authenticate via standard `Authorization: Bearer <token>` headers.
- The Notification Service validates tokens using Identity Service's secret key (`DJANGO_SECRET_KEY`) using constant-time `hmac.compare_digest`.
- Tokens are verified for expiration, valid signature, and valid subject claims.
- Supports both 3-part standard JWTs (`<header>.<payload>.<signature>`) and 2-part transitional tokens (`<payload>.<signature>`).

### 1.2 Inter-Service Machine-to-Machine Authentication
- System calls from Appointment Service, Clinical Service, Identity Service, or the Monolith require header:
  `X-Internal-Service-Key: <INTERNAL_SERVICE_KEY>`
- Key validation uses constant-time string comparison (`hmac.compare_digest`) to prevent timing side-channel attacks.

---

## 2. Role-Based Access Control (RBAC) Matrix

| Endpoint / Operation | Patient | Doctor | Receptionist | Admin / Superuser | Internal Service |
|---|---|---|---|---|---|
| `GET /api/v1/notifications` | Own only | Own only | Own only | All | Denied |
| `GET /api/v1/notifications/{id}` | Own only | Own only | Own only | Yes | Denied |
| `PATCH /api/v1/notifications/{id}/read`| Own only | Own only | Own only | Yes | Denied |
| `PATCH /api/v1/notifications/read-all` | Own only | Own only | Own only | Yes | Denied |
| `DELETE /api/v1/notifications/{id}` | Own only | Own only | Own only | Yes | Denied |
| `GET /api/v1/preferences` | Own only | Own only | Own only | Yes | Denied |
| `PUT /api/v1/preferences` | Own only | Own only | Own only | Yes | Denied |
| `GET /api/v1/templates` | Denied | Denied | Denied | Yes | Denied |
| `POST /api/v1/templates` | Denied | Denied | Denied | Yes | Denied |
| `GET /api/v1/admin/*` | Denied | Denied | Denied | Yes | Denied |
| `POST /api/v1/internal/*` | Denied | Denied | Denied | Denied | **Allowed** |

---

## 3. Recipient Isolation Invariant
- A user cannot read, mark as read, or delete another user's notifications.
- Queries explicitly filter by `Notification.user_id == current_user.user_id`.
- Attempts to query notifications belonging to another user return `403 Forbidden` or `404 Not Found`.

---

## 4. Anti-Injection and Sanitization
- All dynamic template variables are sanitized via Python `html.escape()` prior to rendering.
- Context data containing script tags, HTML tags, or formatting codes are converted into harmless text entities.
- Context keys matching forbidden clinical patterns (`diagnosis`, `medication_name`, `dosage`, `clinical_notes`, `findings`) are dropped to protect sensitive personal health information.

