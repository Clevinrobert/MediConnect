# MediConnect Patient & Provider Service (`patient-provider-service`)

Authoritative clinical taxonomy and user profile management microservice for the MediConnect platform.

---

## 1. Domain Ownership & Responsibilities

- **Clinical Departments**: Department hierarchy, department codes, Head of Department (HOD) affiliations.
- **Specialities**: Medical specialities associated with departments.
- **Doctor Profiles & Directory**: Clinical bio, qualifications, consultation fee, license registration, telehealth availability, and speciality mappings.
- **Patient Profiles**: Demographics (DOB, gender, blood group), emergency contacts, address, confidential baseline medical history.
- **Receptionist Profiles**: Staff ID, desk location, shift scheduling details.
- **Administrator Profiles**: Institutional employee ID, department access scope, executive office location.
- **Database Ownership (Exclusive Writes to 7 Tables)**:
  1. `departments`
  2. `specialities`
  3. `patient_profiles`
  4. `doctor_profiles`
  5. `doctor_specialities`
  6. `receptionist_profiles`
  7. `admin_profiles`

---

## 2. Service Architecture

The service runs as an independent, containerized **FastAPI** microservice backed by **SQLAlchemy 2.0** and **Pydantic v2**.

```
services/patient-provider-service/
├── .dockerignore
├── .env.example
├── Dockerfile
├── requirements.txt
├── README.md
├── API_MAPPING.md
├── DATABASE_OWNERSHIP.md
├── IDENTITY_INTEGRATION.md
├── TEST_REPORT.md
├── src/
│   ├── config.py               # Pydantic Settings & environment variables
│   ├── database.py             # SQLAlchemy 2.0 Engine, sessionmaker, health probes
│   ├── models.py               # Declarative models for 7 target tables
│   ├── schemas.py              # Pydantic v2 DTOs and validation models
│   ├── security.py             # Transitional HMAC-SHA256 token verification & RBAC
│   ├── main.py                 # FastAPI application entrypoint & lifespan
│   ├── api/
│   │   ├── dependencies.py     # Bearer auth & RBAC dependency injectors
│   │   └── v1/
│   │       ├── health.py       # Liveness & readiness probes
│   │       ├── departments.py  # Department catalog & administration
│   │       ├── specialities.py # Speciality catalog & administration
│   │       ├── patients.py     # Patient profile self-service & staff listing
│   │       ├── doctors.py      # Doctor search directory, self-service & admin CRUD
│   │       ├── receptionists.py# Receptionist staff profile management
│   │       ├── admins.py       # Administrator governance profile management
│   │       └── router.py       # Version 1 aggregate router
│   └── services/
│       ├── department_service.py # Department business logic
│       ├── speciality_service.py # Speciality business logic
│       ├── patient_service.py    # Patient profile business logic
│       ├── doctor_service.py     # Doctor search & credential logic
│       └── profile_service.py    # Receptionist & Admin profile logic
└── tests/                      # Comprehensive isolated test suite
```

---

## 3. Environment Variables Reference

| Variable | Type | Default | Description |
|---|---|---|---|
| `SERVICE_HOST` | String | `0.0.0.0` | Bind IP for FastAPI inside container |
| `SERVICE_PORT` | Integer | `8002` | Service port |
| `DEBUG` | Boolean | `False` | Enables Swagger UI (`/docs`) |
| `DJANGO_SECRET_KEY` | String | *(Required from Secret)* | Symmetric key used to verify HMAC tokens issued by Identity Service |
| `DB_HOST` | String | `mysql-service` | MySQL host or Kubernetes Service DNS |
| `DB_PORT` | Integer | `3306` | MySQL port |
| `DB_NAME` | String | `mediconnect` | MySQL database name |
| `DB_USER` | String | `mediconnect_provider_user` | Dedicated least-privilege DB user |
| `DB_PASSWORD` | String | *(Required from Secret)* | Injected password |
| `DB_SSL_CA` | String | `None` | Path to TLS/SSL CA certificate for encrypted DB transit |
| `USE_SQLITE_FALLBACK` | Boolean | `False` | Set `True` only for isolated test harness execution |
| `CORS_ORIGINS` | String | `http://localhost:8000,...` | Allowed CORS origins |

---

## 4. Running Locally

```powershell
# 1. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Set environment variables
$env:PYTHONPATH="services/patient-provider-service"
$env:USE_SQLITE_FALLBACK="True"
$env:DEBUG="True"
$env:SERVICE_PORT="8002"

# 3. Start with Uvicorn
uvicorn src.main:app --host 127.0.0.1 --port 8002 --reload
```

Access Swagger UI at [http://127.0.0.1:8002/docs](http://127.0.0.1:8002/docs).
