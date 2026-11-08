# MediConnect API Conventions & Guidelines

This document governs the design, versioning, data contracts, and error handling for all REST API endpoints created in the MediConnect platform.

---

## 1. API Versioning

All REST API endpoints must be explicitly prefixed with their major version number:

```
/api/v1/{resource}
```

- **Current Version**: `v1`
- Breaking schema changes require introducing a new version namespace (e.g., `/api/v2/`). Minor, backward-compatible additions may be introduced under `v1`.

---

## 2. Resource & Endpoint Naming Conventions

- **URIs**: Lowercase, hyphen-separated for multi-word segments, using plural nouns for resource collections:
  - Good: `/api/v1/appointments`, `/api/v1/doctor-schedules`, `/api/v1/prescriptions`
  - Avoid: `/api/v1/getAppointments`, `/api/v1/appointment_list`
- **HTTP Verbs**:
  - `GET`: Retrieve resource or collection (idempotent, safe).
  - `POST`: Create a new resource or execute an operational action.
  - `PUT`: Completely replace an existing resource.
  - `PATCH`: Partially update specific fields of a resource.
  - `DELETE`: Remove an existing resource.

---

## 3. Standard Response Envelopes

All API endpoints return JSON conforming to the standardized response envelope defined in `backend/shared/utils/responses.py`.

### Successful Response Format (HTTP 200 / 201)
```json
{
  "success": true,
  "message": "Operation completed successfully",
  "data": {
    "id": 101,
    "username": "dr_smith",
    "roles": ["DOCTOR"]
  },
  "error": null,
  "meta": {
    "page": 1,
    "total": 1
  }
}
```

### Error Response Format (HTTP 4xx / 5xx)
```json
{
  "success": false,
  "message": "Invalid credentials provided.",
  "data": null,
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Invalid credentials provided.",
    "details": null
  },
  "meta": {}
}
```

---

## 4. HTTP Status Code Conventions

| HTTP Code | Constant | Usage |
|---|---|---|
| `200 OK` | `HTTP_200_OK` | Successful `GET`, `PUT`, `PATCH`, or general action |
| `201 Created` | `HTTP_201_CREATED` | Successful resource creation via `POST` |
| `204 No Content` | `HTTP_204_NO_CONTENT` | Successful `DELETE` without returning body |
| `400 Bad Request` | `HTTP_400_BAD_REQUEST` | Malformed request syntax or domain rule violation |
| `401 Unauthorized` | `HTTP_401_UNAUTHORIZED` | Missing or invalid authentication token |
| `403 Forbidden` | `HTTP_403_FORBIDDEN` | Authenticated user lacks sufficient role permission |
| `404 Not Found` | `HTTP_404_NOT_FOUND` | Requested entity or endpoint does not exist |
| `409 Conflict` | `HTTP_409_CONFLICT` | Resource conflict (e.g., appointment slot double-booking) |
| `422 Unprocessable Entity`| `HTTP_422_UNPROCESSABLE_ENTITY` | Pydantic payload validation failure |
| `500 Server Error` | `HTTP_500_INTERNAL_SERVER_ERROR` | Unhandled system exception |
| `503 Service Unavailable`| `HTTP_503_SERVICE_UNAVAILABLE` | Database or downstream service unreachable |

---

## 5. Authentication Header Convention

Endpoints requiring authentication accept a signed bearer token:

```http
Authorization: Bearer <signed-token>
```

When unauthenticated or expired, endpoints return `HTTP 401 Unauthorized` with `WWW-Authenticate: Bearer`.

