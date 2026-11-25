# MediConnect Telehealth Service

Autonomous FastAPI microservice for managing secure video consultation sessions associated with existing appointments.

- **Port:** 8006
- **Framework:** FastAPI
- **ORM:** SQLAlchemy 2.0
- **Database:** MySQL 8.4 transitional shared database (`mediconnect`)
- **Owned Tables:** `telehealth_sessions`, `session_participants`, `session_events`

## Responsibilities
- Manage video consultation sessions without becoming the owner of appointments or clinical records.
- Validate appointment existence, doctor assignment, and patient authorization via Appointment Service.
- Abstract meeting providers via `MeetingProvider` interface (defaults to `MockMeetingProvider`).
- Generate short-lived participant access tokens.
- Emit domain events to Notification Service (Port 8005).
- Zero clinical discussion content stored in session metadata.

## Testing
Run isolated tests:
```bash
pytest tests/ -v
```

