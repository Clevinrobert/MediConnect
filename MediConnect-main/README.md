# MediConnect – Hospital Appointment & Telehealth Platform

> **Foundation Phase Architecture**  
> A unified, scalable, and modular hospital management system built with Python, Django, FastAPI, and MySQL, engineered for four-developer Agile collaboration.

---

## 1. Project Technology Stack

- **Backend**: Python 3.10+, Django 5/6, FastAPI, Pydantic v2, Uvicorn
- **Frontend**: Django Templates, HTML5, CSS3, Vanilla JavaScript (Responsive Healthcare Design System)
- **Database**: MySQL 8.0+ (InnoDB) with **Django ORM as the single authoritative schema owner**
- **API Documentation**: Swagger UI (`/docs`), OpenAPI 3.1 (`/openapi.json`), ReDoc (`/redoc`)
- **Infrastructure & Tooling**: Git, Python Virtual Environment (`venv`), PowerShell Scripts, Docker Compose (optional local MySQL container)
- **Deployment**: On-Premises LAN / Local Hospital Workstations (Zero external cloud dependencies)

---

## 2. Directory Architecture

```
MediConnect/
├── frontend/
│   ├── templates/
│   │   ├── base.html              # Core responsive layout & healthcare navbar
│   │   ├── auth/
│   │   │   ├── login.html         # User sign-in interface
│   │   │   └── register.html      # Patient registration interface
│   │   ├── patient/
│   │   │   └── dashboard.html     # Patient portal placeholder
│   │   ├── doctor/
│   │   │   └── dashboard.html     # Doctor consultation placeholder
│   │   └── admin/
│   │       └── dashboard.html     # Hospital administration placeholder
│   ├── static/
│   │   ├── css/style.css          # Healthcare UI design system
│   │   ├── js/main.js             # Mobile navigation & alert handlers
│   │   └── images/                # Static assets & icons
│   └── README.md
│
├── backend/
│   ├── django_app/
│   │   ├── config/                # settings, urls, asgi, wsgi
│   │   ├── apps/
│   │   │   ├── accounts/          # User, Role, UserRole models, views, admin
│   │   │   └── core/              # Landing & role-protected dashboard views
│   │   └── manage.py              # Single authoritative migration runner
│   │
│   ├── fastapi_app/
│   │   ├── api/v1/                # Health & authentication endpoints
│   │   ├── schemas/               # Pydantic validation & transfer schemas
│   │   ├── dependencies/          # Bearer auth & RBAC route dependencies
│   │   ├── core/                  # Configuration & unified exception handlers
│   │   ├── main.py                # FastAPI entry point & OpenAPI config
│   │   └── README.md
│   │
│   ├── shared/
│   │   ├── services/              # AuthService (PBKDF2/Tokens) & UserService
│   │   ├── permissions/           # Authoritative RBAC matrix & RoleEnum
│   │   ├── database/              # MySQL connection manager & health checks
│   │   └── utils/                 # Standard responses & validators
│   │
│   └── requirements.txt           # Unified project dependencies
│
├── database/
│   └── README.md                  # Database conventions & MySQL setup
│
├── storage/
│   └── prescriptions/             # Secure digital prescription storage
│
├── tests/
│   ├── backend/
│   │   ├── test_health.py         # FastAPI liveness & OpenAPI schema tests
│   │   └── test_auth.py           # Tokens, PBKDF2 hashing & Django web views
│   ├── integration/
│   │   └── test_database.py       # Database connectivity & FK relationship tests
│   └── README.md
│
├── docs/
│   ├── architecture.md            # Detailed system architectural specification
│   ├── api-conventions.md         # REST API standards & status codes
│   ├── database-conventions.md    # Authoritative schema ownership & backup guide
│   └── development-workflow.md    # Git Flow & team module assignment guide
│
├── scripts/
│   ├── setup.ps1                  # One-click Windows development setup
│   ├── start_backend.ps1          # Starts FastAPI via Uvicorn (Port 8000)
│   └── start_django.ps1           # Starts Django Web Application (Port 8080)
│
├── .env.example                   # Environment configuration template
├── .gitignore                     # Git ignore rules
├── Dockerfile                     # Unified multi-service container image definition
├── docker-compose.yml             # Full-stack Docker orchestration (MySQL, Django, FastAPI)
├── pytest.ini                     # Pytest configuration
└── README.md                      # Project manual
```

---

## 3. Quickstart with Docker Compose (Recommended)

Run the entire MediConnect platform (MySQL 8, phpMyAdmin GUI, Django Web Portal, and FastAPI REST API) with a single command:

```bash
docker compose up --build
```
*(or `docker-compose up --build`)*

Docker Compose will automatically:
1. Initialize the **MySQL 8** database and execute `database/init.sql`.
2. Launch **phpMyAdmin** database management GUI at [http://localhost:8085/](http://localhost:8085/).
3. Build the unified Python application image.
4. Wait for MySQL to become fully healthy.
5. Execute Django migrations and seed initial roles (`PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`), departments, specialities, and demo accounts.
6. Launch the **Django Web Portal** at [http://localhost:8080/](http://localhost:8080/).
7. Launch the **FastAPI REST API** at [http://localhost:8000/docs](http://localhost:8000/docs).

---

## 4. Quickstart & Installation (Local Windows)

### Automated Setup
Run the included PowerShell setup script:

```powershell
.\scripts\setup.ps1
```

The setup script automatically:
1. Detects Python 3.10+ installation.
2. Initializes the virtual environment in `.\venv`.
3. Installs all required packages from `backend\requirements.txt`.
4. Copies `.env.example` to `.env` if not already present.
5. Verifies MySQL database connectivity.
6. Applies Django migrations to create `users`, `roles`, and `user_roles`.
7. Seeds canonical system roles (`PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`).

---

## 5. Environment Configuration

Copy `.env.example` to `.env` and configure your credentials:

```ini
DJANGO_SECRET_KEY=your-secret-key-here
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=mediconnect
DB_USER=root
DB_PASSWORD=
DB_HOST=127.0.0.1
DB_PORT=3306

FASTAPI_HOST=127.0.0.1
FASTAPI_PORT=8000
FASTAPI_DEBUG=True
```

*(Optional: Set `USE_SQLITE_FALLBACK=True` in `.env` to develop offline or run tests without a live MySQL instance).*

---

## 6. Running the Application Manually

MediConnect uses two lightweight services running concurrently:

### Terminal 1: Django Web Application
```powershell
.\scripts\start_django.ps1
```
- **Web Portal**: [http://127.0.0.1:8080/](http://127.0.0.1:8080/)
- **Patient & Doctor Sign In**: [http://127.0.0.1:8080/login/](http://127.0.0.1:8080/login/)
- **Administrator Sign In**: [http://127.0.0.1:8080/admin-login/](http://127.0.0.1:8080/admin-login/)
- **Register Patient**: [http://127.0.0.1:8080/register/](http://127.0.0.1:8080/register/)
- **Django Admin**: [http://127.0.0.1:8080/django-admin/](http://127.0.0.1:8080/django-admin/)
- **phpMyAdmin DB GUI**: [http://127.0.0.1:8085/](http://127.0.0.1:8085/)

### Terminal 2: FastAPI REST API
```powershell
.\scripts\start_backend.ps1
```
- **Interactive Swagger Docs**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc Documentation**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- **OpenAPI 3.1 Specification**: [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json)
- **Health Liveness Check**: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)
- **Database Readiness Check**: [http://127.0.0.1:8000/api/v1/health/ready](http://127.0.0.1:8000/api/v1/health/ready)

---

## 7. Running Automated Tests

Run the complete test suite across FastAPI, Django views, and Database integration:

```powershell
.\venv\Scripts\pytest -v
```

All 15 foundation tests execute in under 10 seconds and preserve database cleanliness using isolated atomic rollbacks.

---

## 8. Developer Team Guidelines

Refer to the documentation guides in `docs/`:
- [Architecture Guide](docs/architecture.md)
- [API Conventions](docs/api-conventions.md)
- [Database Standards](docs/database-conventions.md)
- [Agile Collaboration Workflow](docs/development-workflow.md)

