# Phase 8 Stage 2 — Database-per-Service Architecture & Deployment Blueprint

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Database Infrastructure Architect & Systems Reliability Engineer  

---

## 1. Executive Summary

The ultimate goal of the MediConnect database modernization is establishing a **Database-per-Service** architecture. In this model, each microservice possesses complete, unshared ownership over its persistence tier.

This document evaluates the two primary deployment models (Model A: Multiple logical databases on a shared MySQL instance vs. Model B: Physically dedicated MySQL database instances per service), provides a comparative engineering trade-off matrix, recommends a practical phased transition roadmap, and details the database specifications, security controls, connection topologies, and disaster recovery strategies.

---

## 2. Architectural Model Comparison: Model A vs. Model B

| Architectural Dimension | Model A: Logical Databases, Single MySQL Host | Model B: Dedicated Physical/Managed DB Instances |
|---|---|---|
| **Description** | 7 logical schemas (`mediconnect_identity`, etc.) hosted on one high-performance MySQL 8.4 LTS instance. | 7 distinct MySQL server instances (e.g. Azure Database for MySQL Flexible Server) per service. |
| **Infrastructure Cost** | **Low:** 1 server/cluster compute footprint; optimal resource utilization for medium hospital loads. | **High:** $7\times$ compute, storage, and licensing costs; idle capacity overhead across low-volume services. |
| **Operational Complexity**| **Low:** Single maintenance window, single replication topology, unified OS patching. | **High:** 7 independent patching cycles, multi-cluster monitoring, multiple firewall configurations. |
| **Failure Isolation** | **Medium:** Instance crash affects all services; noisy-neighbor queries can exhaust shared CPU/IOPS. | **High:** Total blast radius isolation; a crash in Billing never degrades Appointment scheduling. |
| **Independent Scaling** | **Medium:** Vertical scaling applies instance-wide; read replicas scale all databases together. | **High:** High-traffic services (Appointment & Billing) scale compute/IOPS independently of Clinical. |
| **Access Control (RBAC)** | **High:** MySQL `GRANT ... ON db.* TO user@host` enforces strict schema isolation per service. | **Maximum:** Physical network and firewall perimeter isolation per service. |
| **Backup & Restore** | **Moderate:** Granular per-schema logical dumps or coordinated instance-wide physical snapshots. | **Maximum:** Independent point-in-time recovery (PITR) per service without affecting peer data. |
| **Connection Pooling** | **Shared Pool:** Total server connections must accommodate all 7 services ($\approx 200\text{ connections}$). | **Isolated Pools:** Each service configures optimal pool size tailored to its internal concurrency. |
| **Migration Path** | **Zero Friction:** Seamless transition from current shared schema; no network latency penalties. | **Moderate Friction:** Requires cross-VNet network configuration, private DNS endpoints, and TLS certs. |

### Architectural Recommendation for MediConnect
- **Phase 1 (Development, Testing & Initial Production Staging): Model A**
  Deploy 7 segregated logical databases on an enterprise-grade MySQL 8.4 LTS instance. Enforce strict least-privilege credentials so microservices cannot physically query peer schemas.
- **Phase 2 (Enterprise Scale & Regional High Availability): Hybrid Model B**
  Retain low-traffic services (Notification, Telehealth, Patient & Provider) on shared clusters while carving out high-throughput, mission-critical services (Appointment and Billing) into dedicated Azure Database for MySQL Flexible Server instances.

---

## 3. Dedicated Service Database Blueprint (Model A Specification)

```
+--------------------------------------------------------------------------------------------------------+
|                                    MYSQL 8.4 LTS SERVER INSTANCE                                       |
+------------------------------+------------------------------+------------------------------------------+
| mediconnect_identity         | mediconnect_patient_provider | mediconnect_appointment                  |
| User: `identity_svc_user`    | User: `pp_svc_user`          | User: `appointment_svc_user`             |
| Tables: roles, users,        | Tables: departments, doctor_ | Tables: appointments, doctor_schedules,  |
| user_roles                   | profiles, patient_profiles...| doctor_breaks, holidays, unavailable...  |
+------------------------------+------------------------------+------------------------------------------+
| mediconnect_clinical         | mediconnect_notification     | mediconnect_telehealth                   |
| User: `clinical_svc_user`    | User: `notification_svc_user`| User: `telehealth_svc_user`              |
| Tables: consultations,       | Tables: notifications,       | Tables: telehealth_sessions, session_    |
| prescriptions, audit_logs... | preferences, consumed_events | participants, events, webhooks, outbox   |
+------------------------------+------------------------------+------------------------------------------+
| mediconnect_billing                                                                                    |
| User: `billing_svc_user`                                                                               |
| Tables: invoices, invoice_items, payments, refunds, transactions, billing_webhooks, outbox_events      |
+--------------------------------------------------------------------------------------------------------+
```

### 3.1 Database & Security Specifications

| Service | Target Database Name | Dedicated Service User | Scoped Privileges | Minimum Pool Size | Max Overflow |
|---|---|---|---|:---:|:---:|
| **Identity (8001)** | `mediconnect_identity` | `identity_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_identity.*` | 5 | 10 |
| **Patient & Provider (8002)**| `mediconnect_patient_provider` | `pp_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_patient_provider.*`| 10 | 15 |
| **Appointment (8003)** | `mediconnect_appointment` | `appointment_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_appointment.*` | 20 | 20 |
| **Clinical (8004)** | `mediconnect_clinical` | `clinical_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_clinical.*` | 10 | 15 |
| **Notification (8005)**| `mediconnect_notification` | `notification_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_notification.*`| 5 | 10 |
| **Telehealth (8006)** | `mediconnect_telehealth` | `telehealth_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_telehealth.*` | 5 | 10 |
| **Billing (8007)** | `mediconnect_billing` | `billing_svc_user` | `SELECT, INSERT, UPDATE, DELETE` on `mediconnect_billing.*` | 15 | 20 |

### 3.2 Least-Privilege Provisioning Script (MySQL 8.4)
```sql
-- Example for Appointment Service:
CREATE DATABASE IF NOT EXISTS mediconnect_appointment 
CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'appointment_svc_user'@'%' 
IDENTIFIED BY 'AppointmentSecureSecret2026!';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, ALTER 
ON mediconnect_appointment.* TO 'appointment_svc_user'@'%';

-- Revoke all global and cross-schema access
REVOKE ALL PRIVILEGES ON *.* FROM 'appointment_svc_user'@'%';
FLUSH PRIVILEGES;
```

---

## 4. Connection Resilience, Healthchecks & Observability

### 4.1 SQLAlchemy Engine Configuration
Every microservice standardizes on resilient connection pool parameters in its `session.py`:
```python
engine = create_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_timeout=15,          # Timeout waiting for pool connection
    pool_recycle=1800,        # Recycle idle connections every 30 mins
    pool_pre_ping=True,       # Detect severed connections before issuing queries
    connect_args={
        "connect_timeout": 5,
        "charset": "utf8mb4",
    }
)
```

### 4.2 Liveness & Readiness Healthcheck Probes
Each service's `/health` endpoint distinguishes between:
- **Liveness (`/health/live`):** Returns HTTP 200 if the FastAPI process is responsive.
- **Readiness (`/health/ready`):** Executes `SELECT 1;` against its dedicated database. If MySQL is unreachable, returns HTTP 503 Service Unavailable, preventing ingress routing to an unready container.

---

## 5. Backup, Disaster Recovery & Compliance

1. **Point-in-Time Recovery (PITR):** MySQL InnoDB binary logging (`log_bin=ON`) with 7-day retention enables restoring any service database to a precise microsecond timestamp.
2. **Per-Service Logical Dumps:** Daily automated backups execute isolated `mysqldump` per schema:
   ```bash
   mysqldump --single-transaction --quick --routines --triggers \
     -u backup_agent -p mediconnect_billing > mediconnect_billing_$(date +%Y%m%d).sql
   ```
3. **Encryption Standards:**
   - **In-Transit:** Mandatory TLS 1.3 (`ssl_mode=REQUIRED`).
   - **At-Rest:** MySQL InnoDB Tablespace Encryption enabled via AES-256 (`default_table_encryption=ON`).
4. **Data Retention & Archival Policies:**
   - `clinical_audit_logs`: Retained for 7 years per HIPAA requirements (append-only, immutable).
   - `outbox_events`: Successfully delivered events (`status = 'delivered'`) purged after 14 days.
   - `consumed_events`: Deduplication hashes retained for 30 days.

