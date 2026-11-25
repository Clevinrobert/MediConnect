# Phase 8 Stage 3 — Wave 1: Cross-Service Integration Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_CROSS_SERVICE_INTEGRATION_REPORT.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Participating Services:**
- Identity Service (Port 8001, Schema `mediconnect_identity_test`)
- Patient & Provider Service (Port 8002, Schema `mediconnect_patient_provider_test`)
**Git Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Executive Summary

Phase 8 Stage 3 Wave 1 verified the cross-service collaboration between **Identity Service** and **Patient & Provider Service** in a fully decoupled Database-per-Service environment.

The tests confirmed that token-based authentication propagates seamlessly across service boundaries, logical user identifiers (`user_id`) resolve profiles without distributed transactions or cross-database queries, missing entities are safely handled, and least-privilege database user boundaries prevent unauthorized cross-schema access.

$$\mathbf{CROSS-SERVICE \ INTEGRATION \ VERDICT: \quad PASS}$$

---

## 2. Integration Scenarios Validated

```mermaid
sequenceDiagram
    autonumber
    actor Client as Physician / Patient
    participant Auth as Identity Service (8001)<br/>DB: mediconnect_identity_test
    participant Prov as Patient & Provider (8002)<br/>DB: mediconnect_patient_provider_test

    Client->>Auth: POST /api/v1/auth/login (credentials)
    Auth->>Auth: Verify PBKDF2 hash & roles
    Auth-->>Client: 200 OK + HMAC Bearer Token (sub=user_id)
    
    Client->>Prov: GET /api/v1/doctors/me (Bearer Token)
    Prov->>Prov: Verify HMAC signature using DJANGO_SECRET_KEY
    Prov->>Prov: Extract logical user_id from token sub
    Prov->>Prov: Query doctor_profiles WHERE user_id = sub
    Prov-->>Client: 200 OK (Doctor profile, license, fees)
```

### Scenario 1: User Creation, Token Issuance, and Profile Resolution
1. Identity Service created a physician user (`dr_roberts`) in `mediconnect_identity_test.users` with `id=5`.
2. Identity assigned role `DOCTOR` in `user_roles`.
3. Identity generated an HMAC-SHA256 signed Bearer token with payload:
   `{"sub": "5", "username": "dr_roberts", "roles": ["DOCTOR"], "exp": ...}`.
4. Patient & Provider Service decoded and verified the token signature using the shared `DJANGO_SECRET_KEY` without querying the Identity database.
5. Patient & Provider queried `doctor_profiles` matching `user_id = 5` and successfully resolved clinical profile with license `MD-2026-GEN-7711`.
- **Result:** **PASS**

### Scenario 2: Unknown User ID Handling
1. A request attempted to resolve a profile for non-existent logical `user_id = 99999`.
2. Patient & Provider queried `patient_profiles` and returned `None`.
3. API framework maps `None` to `HTTP 404 Not Found` without database exception or connection leak.
- **Result:** **PASS**

### Scenario 3: Deactivated User Handling
1. A physician user in Identity Service was marked `is_active = 0`.
2. Identity Service authentication dependency (`get_current_user`) checks `is_active` and throws `HTTP 403 Forbidden` (`User account is deactivated`).
3. Prevents deactivated users from generating new tokens or executing hospital workflows.
- **Result:** **PASS**

### Scenario 4: Cross-Database Grant Isolation
1. **Identity User Isolation:** `mediconnect_identity_user` attempted to issue a direct SQL query against `mediconnect_patient_provider_test.departments`.
   - **Observed:** Rejected with MySQL Error 1142 (`SELECT command denied to user 'mediconnect_identity_user'@'%' for table 'departments'`).
2. **Provider User Isolation:** `mediconnect_provider_user` attempted to query `mediconnect_identity_test.users`.
   - **Observed:** Rejected with MySQL Error 1142 (`SELECT command denied to user 'mediconnect_provider_user'@'%' for table 'users'`).
- **Result:** **PASS (Total Logical and Operational Isolation)**

---

## 3. Contract Compatibility Verification

| Endpoint Contract | Monolithic Schema | Wave 1 Decoupled Schema | Regression Detected? |
| :--- | :--- | :--- | :---: |
| `POST /api/v1/auth/token` | Returns `access_token` + `token_type` | Returns identical Bearer token | **NO** |
| `GET /api/v1/auth/me` | Returns user dict with `roles` list | Returns identical user dict | **NO** |
| `POST /api/v1/patients/profile` | Accepts patient profile payload | Accepts identical payload, maps `user_id` | **NO** |
| `GET /api/v1/doctors/{id}` | Returns doctor details & department | Returns identical doctor details & dept | **NO** |
| `GET /api/v1/departments` | Returns list of active departments | Returns identical department list | **NO** |

---
*End of Cross-Service Integration Report.*

