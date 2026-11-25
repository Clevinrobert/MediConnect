# MediConnect Notification Service

Autonomous FastAPI microservice for in-app notifications, user delivery preferences, safe templates, and multi-channel delivery (Email, SMS, WhatsApp).

- **Port:** 8005
- **Framework:** FastAPI
- **ORM:** SQLAlchemy 2.0
- **Database:** MySQL 8.4 transitional shared database (`mediconnect`)
- **Owned Tables:** `notifications`, `notification_preferences`, `notification_templates`, `notification_delivery_attempts`

## Features
- Multi-channel delivery: In-App, Email (SMTP/Mock), SMS (Twilio/Mock), WhatsApp (Meta/Mock).
- Safe anti-injection template rendering with HTML sanitization.
- Clinical privacy invariant enforcement: strictly suppresses diagnosis, medication names, and dosages.
- Background delivery retry worker with exponential backoff and dead-letter queue escalation.
- Constant-time internal M2M HMAC key verification (`X-Internal-Service-Key`).
- Recipient isolation ensuring users can only read their own notifications.

## Testing
Run unit and integration tests:
```bash
pytest tests/ -v
```

