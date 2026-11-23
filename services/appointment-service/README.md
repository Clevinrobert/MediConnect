# MediConnect — Appointment Service (Port 8003)

The **Appointment Service** is an independent FastAPI microservice responsible for doctor availability calculation, shift schedules, break intermissions, holidays, unavailability intervals, and appointment booking/lifecycle management for the MediConnect platform.

---

## 1. Key Features

- **Slot Generation Engine:** Real-time generation of bookable 30-minute intervals based on weekly shift schedules, with automatic exclusion of breaks, holidays, temporary unavailability, past slots, and inactive departments.
- **Pessimistic Concurrency Control:** Row-level `SELECT ... FOR UPDATE` locking preventing simultaneous double bookings with automated deadlock retries (`@retry_on_deadlock`).
- **Deadlock-Free Rescheduling:** Deterministic ascending doctor ID lock acquisition eliminating cyclic AB-BA deadlocks during multi-doctor schedule modifications.
- **Role-Based Access Control (RBAC):** Strict JWT claims validation across PATIENT, DOCTOR, RECEPTIONIST, and ADMIN personas.
- **Clinical Data Masking:** Receptionists and administrators receive administrative views where patient clinical visit reasons are strictly masked to `null`.
- **Soft Cancellation:** Immediate release of slots upon cancellation while preserving audit trails and cancellation rationale.

---

## 2. Directory Structure

```text
services/appointment-service/
├── .dockerignore
├── .env.example
├── Dockerfile
├── requirements.txt
├── README.md
├── DATABASE_OWNERSHIP.md
├── API_MAPPING.md
├── CONCURRENCY_DESIGN.md
├── SECURITY.md
├── TEST_REPORT.md
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── security.py
│   ├── main.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py
│   │       ├── availability.py
│   │       ├── appointments.py
│   │       ├── schedules.py
│   │       ├── admin_appointments.py
│   │       └── admin_schedules.py
│   └── services/
│       ├── __init__.py
│       ├── concurrency.py
│       ├── slot_service.py
│       ├── booking_service.py
│       └── schedule_service.py
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_health.py
    ├── test_slot_engine.py
    ├── test_booking.py
    ├── test_rescheduling.py
    ├── test_cancellation.py
    ├── test_schedules_breaks.py
    ├── test_holidays_unavailability.py
    ├── test_admin_appointments.py
    ├── test_admin_schedules.py
    ├── test_rbac_security.py
    └── test_concurrency_race.py
```

---

## 3. Configuration & Environment Variables

| Variable | Default Value | Description |
|---|---|---|
| `SERVICE_PORT` | `8003` | Port the FastAPI service listens on |
| `SERVICE_HOST` | `0.0.0.0` | Host bind address |
| `MYSQL_HOST` | `127.0.0.1` | MySQL server host |
| `MYSQL_PORT` | `3306` | MySQL port |
| `MYSQL_USER` | `mediconnect_appointment_user` | Dedicated service DB user |
| `MYSQL_PASSWORD` | `""` | Database password |
| `MYSQL_DATABASE` | `mediconnect` | MediConnect database name |
| `USE_SQLITE_FALLBACK`| `False` | Enables isolated in-memory SQLite (used during automated tests) |
| `DJANGO_SECRET_KEY` | `""` | Shared HMAC secret key for Identity Service JWT validation |
| `CORS_ORIGINS` | `["http://localhost:3000"]`| Allowed CORS frontend origins |

---

## 4. Local Development

### 4.1 Running with Python Virtualenv

```bash
cd services/appointment-service
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt

# Run service
uvicorn src.main:app --host 0.0.0.0 --port 8003 --reload
```

### 4.2 Running Automated Tests

```bash
# Run isolated test suite
python -m pytest tests/ -v
```

---

## 5. Docker Deployment

### 5.1 Build Container

```bash
docker build -t mediconnect-appointment-service:latest -f Dockerfile .
```

### 5.2 Run Container

```bash
docker run -d \
  --name mediconnect-appointment-service \
  -p 8003:8003 \
  -e MYSQL_HOST=host.docker.internal \
  -e MYSQL_USER=mediconnect_appointment_user \
  -e MYSQL_PASSWORD=SecureAppointmentPassword2026! \
  -e MYSQL_DATABASE=mediconnect \
  -e DJANGO_SECRET_KEY=shared-production-secret \
  mediconnect-appointment-service:latest
```

---

## 6. Health & Monitoring

- **Liveness Probe:** `GET /health` -> `{"status": "healthy", "service": "appointment-service"}`
- **Readiness Probe:** `GET /ready` -> `{"status": "ready", "database": "connected"}`
- **Interactive Documentation:** `GET /docs` (Swagger UI) or `GET /redoc`
