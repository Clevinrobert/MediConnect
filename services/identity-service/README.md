# MediConnect Identity Service (`identity-service`)

Authoritative user authentication, credential verification, token issuance, and Role-Based Access Control (RBAC) microservice for the MediConnect platform.

---

## 1. Domain Ownership & Responsibilities

- **Authentication**: User login, logout, credential verification against PBKDF2-SHA256 password hashes.
- **Token Management**: Issuance and signature verification of signed HMAC-SHA256 authentication tokens matching the existing MediConnect token contract.
- **Role-Based Access Control (RBAC)**: Canonical role hierarchy (`ADMIN`, `DOCTOR`, `PATIENT`, `RECEPTIONIST`), role assignment, and authorization policy enforcement.
- **User Management**: Self-service patient registration, administrative user provisioning, profile retrieval, and status activation/deactivation with self-lockout prevention.
- **Database Ownership (Exclusive Writes)**:
  - `users`
  - `roles`
  - `user_roles`

---

## 2. Service Architecture

The Identity Service runs as an independent, containerized **FastAPI** microservice utilizing an isolated, standalone **Django ORM** configuration strictly mapped to the identity tables.

```
services/identity-service/
├── .dockerignore
├── .env.example
├── Dockerfile
├── README.md
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── apps.py                 # Django app configuration ('src')
│   ├── config.py               # Pydantic Settings & environment variables
│   ├── database.py             # Django ORM bootstrap & DB connectivity probes
│   ├── db_settings.py          # Standalone minimal Django settings module
│   ├── main.py                 # FastAPI application entrypoint & lifespan
│   ├── models.py               # Authoritative User, Role, UserRole models
│   ├── rbac.py                 # System roles, permission checks, redirects
│   ├── schemas.py              # Pydantic v2 DTOs and validation models
│   ├── security.py             # PBKDF2-SHA256 hashing & HMAC-SHA256 tokens
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py     # Bearer token auth & RBAC dependencies
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── auth.py         # Login, /me, and patient registration
│   │       ├── health.py       # Kubernetes liveness and readiness probes
│   │       ├── router.py       # Version 1 aggregate router
│   │       └── users.py        # Admin user CRUD and status management
│   └── services/
│       ├── __init__.py
│       ├── auth_service.py     # Authentication logic
│       └── user_service.py     # User lifecycle, queries, and transactions
└── tests/                      # Comprehensive isolated test suite
```

---

## 3. Environment Variables Reference

| Variable | Type | Default | Description |
|---|---|---|---|
| `SERVICE_HOST` | String | `0.0.0.0` | Bind IP for the FastAPI server |
| `SERVICE_PORT` | Integer | `8001` | Listening port for Identity Service |
| `DEBUG` | Boolean | `False` | Enables Swagger UI (`/docs`) and verbose logging |
| `DJANGO_SECRET_KEY` | String | (Production default) | Symmetric key used for HMAC-SHA256 token signing and verification |
| `TOKEN_EXPIRATION_SECONDS` | Integer | `86400` (24h) | Token lifespan in seconds |
| `DB_HOST` | String | `127.0.0.1` | MySQL 8.4 database host |
| `DB_PORT` | Integer | `3306` | MySQL port |
| `DB_NAME` | String | `mediconnect` | MySQL database name |
| `DB_USER` | String | `root` | MySQL user with read/write access to identity tables |
| `DB_PASSWORD` | String | `""` | MySQL user password |
| `USE_SQLITE_FALLBACK` | Boolean | `False` | Set `True` for isolated testing without live MySQL |
| `CORS_ORIGINS` | String | `http://localhost:8000,...` | Comma-delimited list of allowed CORS origins |

---

## 4. API Endpoints Specification

### 4.1 Health and Readiness Probes

- **`GET /health`**
  - **Description**: Kubernetes liveness probe.
  - **Auth**: None.
  - **Response 200**:
    ```json
    {
      "status": "healthy",
      "timestamp": "2026-11-23T06:00:00Z",
      "service": "identity-service",
      "version": "1.0.0"
    }
    ```

- **`GET /health/ready`**
  - **Description**: Kubernetes readiness probe. Actively checks database socket connectivity.
  - **Auth**: None.
  - **Response 200**: Database connected (`"status": "ready"`).
  - **Response 503**: Database unreachable (`"status": "unhealthy"`).

### 4.2 Authentication

- **`POST /api/v1/auth/token`**
  - **Description**: User login. Verifies credentials against PBKDF2-SHA256 password hashes.
  - **Request Body**:
    ```json
    {
      "username": "dr.smith@mediconnect.com",
      "password": "SecurePassword123"
    }
    ```
  - **Response 200**:
    ```json
    {
      "token": "eyJzdWIiOiIx...<b64payload>.<b64hmac>",
      "token_type": "Bearer",
      "expires_in": 86400,
      "user": {
        "id": 1,
        "username": "dr.smith",
        "email": "dr.smith@mediconnect.com",
        "phone": "+15551234567",
        "is_active": true,
        "is_verified": true,
        "roles": ["DOCTOR"]
      }
    }
    ```

- **`GET /api/v1/auth/me`**
  - **Description**: Retrieves current authenticated user profile and roles.
  - **Auth**: `Bearer <token>`.

- **`POST /api/v1/auth/register`**
  - **Description**: Self-service registration for new patients. Automatically assigns `PATIENT` role.
  - **Response 201**: Returns created user profile.

### 4.3 User Administration (Requires `ADMIN` role)

- **`GET /api/v1/admin/users`**: List users with query, role, and pagination filters.
- **`GET /api/v1/admin/users/{user_id}`**: Get user profile and roles by user ID.
- **`POST /api/v1/admin/users`**: Provision a new staff or patient account with arbitrary roles.
- **`PUT /api/v1/admin/users/{user_id}`**: Update user email, phone, or role assignments.
- **`PATCH /api/v1/admin/users/{user_id}/status`**: Activate or deactivate an account (enforces self-deactivation protection for administrators).

---

## 5. Token Compatibility Contract

The Identity Service preserves 100% backward compatibility with the existing MediConnect token format:

$$\text{Token} = \text{Base64Url}(\text{JSON Payload}) \parallel \text{.} \parallel \text{Base64Url}(\text{HMAC-SHA256}(K, \text{Base64Url}(\text{JSON Payload})))$$

Where:
- $K = \text{DJANGO\_SECRET\_KEY}$
- Payload format:
  ```json
  {
    "sub": "1",
    "username": "admin",
    "roles": ["ADMIN"],
    "exp": 1795411200
  }
  ```

Other downstream services (`patient-provider-service`, `appointment-service`, `clinical-service`) can independently validate tokens using the shared symmetric key without synchronous network hops to `identity-service`.

---

## 6. Running Locally

### Step 1: Activate Virtual Environment
```powershell
.\.venv\Scripts\Activate.ps1
```

### Step 2: Set Environment Variables
```powershell
$env:PYTHONPATH="services/identity-service"
$env:USE_SQLITE_FALLBACK="True"
$env:DEBUG="True"
```

### Step 3: Run with Uvicorn
```powershell
uvicorn src.main:app --host 127.0.0.1 --port 8001 --reload
```

Access Swagger UI at [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs).

---

## 7. Running in Docker

```bash
# Build Docker image
docker build -t mediconnect/identity-service:1.0.0 services/identity-service

# Run container
docker run -d \
  --name identity-service \
  -p 8001:8001 \
  -e DJANGO_SECRET_KEY="production-secret-key" \
  -e DB_HOST="mysql-server" \
  -e DB_NAME="mediconnect" \
  -e DB_USER="mediconnect_user" \
  -e DB_PASSWORD="db_password" \
  mediconnect/identity-service:1.0.0
```
