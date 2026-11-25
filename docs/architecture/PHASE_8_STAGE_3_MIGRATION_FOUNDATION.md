# Phase 8 Stage 3 — Wave 0: Migration Foundation Architecture Report

**Document Reference:** `docs/architecture/PHASE_8_STAGE_3_MIGRATION_FOUNDATION.md`  
**Execution Date:** November 24, 2026  
**Auditor / Engineer:** Principal Database Migration Engineer & Microservices Reliability Architect  
**Repository:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Scope:** Migration Tooling, Database Isolation, Least-Privilege Credentials, Connection Management, and DDL Safety Protocols.

---

## 1. Executive Summary

Phase 8 Stage 3 Wave 0 establishes the operational and architectural foundation for migrating MediConnect from a monolithic shared database into a production-ready **Database-per-Service** architecture on MySQL 8.4 LTS.

This document details:
1. The migration tooling strategy across heterogeneous service frameworks.
2. The isolated database naming conventions and lifecycle management on port 3307.
3. The least-privilege credential matrix enforcing cross-service read/write isolation.
4. SQLAlchemy and Django connection pool and session configurations.
5. Migration safety protocols and non-transactional DDL recovery procedures.

---

## 2. Migration Tooling Discovery & Strategy

### 2.1 The Heterogeneous ORM Landscape
The MediConnect repository comprises services utilizing two distinct ORM paradigms:
1. **Django ORM Services:**
   - `identity-service` (Port 8001): Manages `users`, `roles`, `user_roles`. Uses Django's authentication and security framework.
2. **SQLAlchemy 2.0 Services:**
   - `patient-provider-service` (Port 8002): Manages 7 profile and departmental tables.
   - `appointment-service` (Port 8003)
   - `clinical-service` (Port 8004)
   - `notification-service` (Port 8005)
   - `telehealth-service` (Port 8006)
   - `billing-service` (Port 8007)

### 2.2 Tooling Policy: Strict Single-Owner Migration Systems
To prevent schema divergence, race conditions, and competing metadata registries:
- **Rule 1 (Single Ownership):** Each microservice's database schema is governed by exactly ONE migration mechanism.
- **Rule 2 (Django ORM Context):** `identity-service` utilizes Django's schema management engine (`django.core.management.call_command("migrate")`) with `pymysql.install_as_MySQLdb()` to drive MySQL 8.4 schema generation.
- **Rule 3 (SQLAlchemy 2.0 Context):** `patient-provider-service` (and downstream standalone services) utilizes SQLAlchemy 2.0 declarative metadata definitions and native DDL execution.
- **Rule 4 (No Dual-Driver Ownership):** At no point will both Alembic and Django migrations target the same physical tables.

---

## 3. Isolated Database Naming & Lifecycle

All Stage 3 validation schemas are hosted within the isolated container `mediconnect-mysql84-test` on `127.0.0.1:3307`.

### 3.1 Stage 3 Schemas

| Service | Target Database Name | Collation | Storage Engine |
| :--- | :--- | :--- | :--- |
| **Identity Service** | `mediconnect_identity_test` | `utf8mb4_unicode_ci` | InnoDB |
| **Patient & Provider Service** | `mediconnect_patient_provider_test` | `utf8mb4_unicode_ci` | InnoDB |

### 3.2 Safety Checks Prior to Schema Provisioning
Before issuing `CREATE DATABASE`:
1. Connect strictly to host `127.0.0.1` and port `3307`. Zero connections to `3306` or `5432`.
2. Execute `SHOW DATABASES` to verify that target names do not collide with existing databases.
3. Confirm that existing Stage 1 databases (`mediconnect_integration_test`, `mediconnect_appointment_test`, `mediconnect_billing_test`) remain completely untouched.

---

## 4. Least-Privilege Database User Matrix

In the monolithic architecture, services connected using broad or shared root credentials. In the Database-per-Service architecture, strict role-based access control (RBAC) is enforced at the MySQL grant level.

### 4.1 Dedicated User Accounts

```
========================================================================================
LEAST-PRIVILEGE USER MATRIX & GRANT ISOLATION
========================================================================================
User Account: mediconnect_identity_user
  Host: '%'
  Authorized Database: mediconnect_identity_test
  Granted Privileges: SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER, INDEX, REFERENCES
  Forbidden Databases: mediconnect_patient_provider_test, mediconnect_appointment_test, 
                       mediconnect_billing_test, mediconnect_integration_test
  Enforcement: Any query referencing another schema returns MySQL Error 1044 / 1142.

User Account: mediconnect_provider_user
  Host: '%'
  Authorized Database: mediconnect_patient_provider_test
  Granted Privileges: SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER, INDEX, REFERENCES
  Forbidden Databases: mediconnect_identity_test, mediconnect_appointment_test, 
                       mediconnect_billing_test, mediconnect_integration_test
  Enforcement: Any query referencing another schema returns MySQL Error 1044 / 1142.
========================================================================================
```

### 4.2 Security Verification Protocol
The provisioning routine must programmatically verify isolation:
1. Connect as `mediconnect_identity_user` $\rightarrow$ Attempt `SELECT * FROM mediconnect_patient_provider_test.departments;` $\rightarrow$ Expect `OperationalError: (1142 / 1044) Access denied`.
2. Connect as `mediconnect_provider_user` $\rightarrow$ Attempt `SELECT * FROM mediconnect_identity_test.users;` $\rightarrow$ Expect `OperationalError: (1142 / 1044) Access denied`.

---

## 5. Connection Management & Pooling Configuration

### 5.1 SQLAlchemy 2.0 Engine Configuration (`patient-provider-service`)
```python
engine = create_engine(
    database_url,
    pool_pre_ping=True,      # Tests connection liveness with 'SELECT 1' before checkout
    pool_size=10,            # Steady-state connection pool size
    max_overflow=20,         # Maximum surge connections allowed under peak traffic
    pool_recycle=1800,       # Recycles connections every 30 minutes to prevent stale TCP drops
    pool_timeout=30,         # Max wait time for an available connection from pool
    echo=False,              # Clean production logging
)
```

### 5.2 Django ORM Configuration (`identity-service`)
```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": "mediconnect_identity_test",
        "USER": "mediconnect_identity_user",
        "PASSWORD": "<SECRET>",
        "HOST": "127.0.0.1",
        "PORT": "3307",
        "CONN_MAX_AGE": 300,  # Reuses database connections for up to 5 minutes
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}
```

---

## 6. Migration Safety & DDL Reversibility Protocol

### 6.1 MySQL DDL Implicit Commit Warning
> [!WARNING]
> Unlike PostgreSQL, MySQL does **NOT** support transactional DDL. Any execution of `CREATE TABLE`, `ALTER TABLE`, or `DROP TABLE` causes an **implicit commit** of any open transaction and cannot be rolled back with `ROLLBACK`.

### 6.2 Safe Migration Procedure
Every schema migration executed in Stage 3 adheres to a six-stage lifecycle:
1. **Pre-Flight Inspection:**
   - Verify server version (`SELECT VERSION();` $\rightarrow$ MySQL 8.4).
   - Check available disk space and connection health.
   - Verify current schema state and record table inventories.
2. **Pre-Migration Snapshot:**
   - Capture complete DDL structure of existing tables using `SHOW CREATE TABLE`.
3. **Execution with Session Safeguards:**
   - Set strict execution timeouts: `SET SESSION lock_wait_timeout = 10;`.
   - Apply DDL migration statements sequentially.
4. **Post-Migration Verification:**
   - Re-inspect table names, column data types, unique constraints, and indexes.
   - Validate that table row counts and constraints match target invariants.
5. **Rollback & Recovery Plan:**
   - Because DDL cannot be rolled back via SQL `ROLLBACK`, every migration script must provide an explicit, tested **Reverse DDL Script** (Down-Migration).
   - In the event of catastrophic failure, ephemeral test databases can be cleanly dropped and re-provisioned from scratch.

---
*End of Migration Foundation Architecture Report.*

