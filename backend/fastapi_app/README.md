# MediConnect FastAPI REST API

The FastAPI service delivers the high-performance, asynchronous REST API layer for MediConnect, providing health checks, automated Swagger/OpenAPI documentation, and authentication contracts.

## Capabilities

- **Framework**: FastAPI (Asynchronous Python 3.14+)
- **Data Validation**: Pydantic v2
- **Documentation**: Swagger UI at `/docs`, ReDoc at `/redoc`, OpenAPI JSON at `/openapi.json`
- **Port**: Default `8000` (configurable via `FASTAPI_PORT` in `.env`)
- **Shared Architecture**: Direct access to the shared MySQL database and Django ORM models without duplicated schemas.

## Available Endpoints (v1)

### Health & Monitoring
- `GET /api/v1/health`  
  Returns application health, version, and server timestamp.
- `GET /api/v1/health/ready`  
  Verifies database connectivity and readiness. Returns HTTP 200 when ready or HTTP 503 if database is unreachable.

### Authentication & Identity
- `GET /api/v1/auth/me`  
  Returns the authenticated user's basic profile and assigned roles. Requires `Authorization: Bearer <token>` header.
- `POST /api/v1/auth/token`  
  Issues a signed authentication token using credentials verified against the shared database.

## Running the API

### From project root using PowerShell:
```powershell
.\scripts\start_backend.ps1
```

### Or using Uvicorn directly from virtual environment:
```powershell
.\venv\Scripts\Activate.ps1
cd backend\fastapi_app
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

