# Telehealth Service Security Architecture

**Service:** Telehealth Service  
**Port:** 8006  
**Security Scope:** Authentication, Participant Authorization, Room Access Tokens, Webhook Verification, and PHI Isolation.

---

## 1. Authentication & Identity Verification

### 1.1 Shared JWT Secrets
- The service validates incoming Bearer tokens using `JWT_SECRET_KEY` and `JWT_ALGORITHM` (HS256) aligned with Identity Service (Port 8001).
- Tokens are decoded to extract:
  - `sub`: User ID (integer)
  - `role`: User role (`patient`, `doctor`, `admin`, `staff`)
  - `exp`: Expiration timestamp (checked with clock skew tolerance)

### 1.2 Inter-Service Communication Key
- For background or service-to-service calls (e.g., automated appointment session setup), the service supports an internal key passed via `X-Internal-Service-Key` matching `INTERNAL_SERVICE_KEY`.

---

## 2. Participant Isolation & Authorization Rules

A primary vulnerability in telehealth platforms is room URL eavesdropping or unauthorized entry. MediConnect enforces strict participant boundary verification:

1. **Room Registration:** During session creation, only the assigned Doctor and Patient IDs are inserted into `session_participants`.
2. **Access Token Generation:**
   - When `POST /api/v1/sessions/{id}/token` is invoked, the service verifies that `current_user.id` exists in `session_participants` for that specific session.
   - Unauthorized users receive `403 Forbidden` (`User is not an authorized participant in this session`).
3. **Session Visibility:**
   - `GET /api/v1/sessions/{id}` rejects any user whose ID is not associated with the session, unless they hold the global `admin` role.

---

## 3. Short-Lived Room Tokens

- Room tokens are cryptographically generated and have an expiration strictly capped at 3600 seconds (1 hour).
- Tokens encode the specific room name, user ID, role, and an HMAC-SHA256 signature generated with `TELEHEALTH_PROVIDER_API_SECRET`.
- Even if a meeting URL is leaked, an unauthenticated third party cannot connect without a valid, signed participant token.

---

## 4. Webhook Ingestion & Signature Verification

- Provider callbacks (e.g., room status, participant disconnects) sent to `/api/v1/webhooks/telehealth` require an `X-Webhook-Signature` header.
- The service computes an HMAC-SHA256 signature over the raw request payload using `TELEHEALTH_WEBHOOK_SECRET` and compares it using constant-time comparison (`hmac.compare_digest`).
- Requests with missing or invalid signatures are rejected immediately with `401 Unauthorized`.

---

## 5. Protected Health Information (PHI) Isolation

1. **No Medical Text Storage:**
   - The Telehealth schema contains zero columns for clinical notes, diagnostic codes, prescription data, or medical histories.
   - Diagnostic recording occurs exclusively within Clinical Service (`consultations` table).
2. **Sanitized Operational Logging:**
   - Loggers are configured to mask sensitive headers and prevent query parameter leakage.
   - Token parameters and secret keys are never emitted in logs.

