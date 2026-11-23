# Patient & Provider Service — Identity Integration Specification

---

## 1. Overview

The `patient-provider-service` delegates all authentication, password management, and user lifecycle operations strictly to `identity-service`. It does **not** store passwords, create a local `users` table, or issue authentication tokens.

```
┌─────────────────────────────────┐                 ┌─────────────────────────────────┐
│        identity-service         │                 │    patient-provider-service     │
│  - Owns: users, roles           │                 │  - Owns: departments, doctors,  │
│  - Authenticates credentials    │                 │          patients, profiles     │
│  - Issues signed Bearer token   │                 │  - Validates Bearer token       │
└────────────────┬────────────────┘                 └────────────────▲────────────────┘
                 │                                                   │
                 │ 1. POST /api/v1/auth/token                        │ 2. GET /api/v1/patients/me
                 │    Returns Bearer Token                           │    Header: Bearer <token>
                 ▼                                                   │
        [ Client / Frontend ]────────────────────────────────────────┘
```

---

## 2. Transitional Token Verification Contract

During the initial microservices architecture, the service verifies incoming requests using the unified **HMAC-SHA256 signed token contract**:

$$\text{Token} = \text{Base64Url}(\text{JSON Payload}) \mathbin{\Vert} \text{.} \mathbin{\Vert} \text{Base64Url}(\text{HMAC-SHA256}(K, \text{Base64Url}(\text{JSON Payload})))$$

Where:
- $K = \text{DJANGO\_SECRET\_KEY}$
- Verified in constant time via `hmac.compare_digest` to prevent timing attacks.
- Payload claims decoded:
  ```json
  {
    "sub": "101",
    "username": "dr.smith",
    "roles": ["DOCTOR"],
    "exp": 1795411200
  }
  ```

---

## 3. RBAC Enforcement & Identity Isolation Rules

1. **Patient Data Isolation**:
   - When a user accesses `/api/v1/patients/me`, the service queries `patient_profiles` where `user_id == token["sub"]`.
   - When a user accesses `/api/v1/patients/{patient_id}`, non-staff users can only access the record if `profile.user_id == token["sub"]`. Otherwise, `403 Forbidden` is returned.
2. **Doctor Credential Protection**:
   - `/api/v1/doctors/me` is restricted strictly to users possessing the `DOCTOR` role.
   - Doctor administrative provisioning (`POST /api/v1/doctors`) requires the `ADMIN` role.
3. **Clinical Taxonomy Management**:
   - Creating or updating departments and specialities strictly requires `ADMIN`.
4. **Zero Secret Exposure**:
   - `DJANGO_SECRET_KEY` is loaded securely from environment variables.
   - Secrets are never logged or returned in error payloads.

---

## 4. Phase 8 Migration to Asymmetric Tokens (JWT / RS256)

In Phase 8:
- `identity-service` will sign tokens using its private RSA/EC key.
- `patient-provider-service` will verify tokens using the public key (or via JWKS endpoint `/.well-known/jwks.json`), eliminating the need to distribute signing secrets to downstream services.
