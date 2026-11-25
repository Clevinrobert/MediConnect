# Phase 8 Stage 2 — Migration Register & Reusable Rollback Checklist

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Database Migration Engineer & DevOps Lead  

---

## 1. Authoritative Migration Register

| Migration ID | Target Service | Change Description | Preceding Dependencies | Expected Duration | Locking Implications (MySQL 8.4) | Data Transformation | Rollback Supported? | Backward Compatible? | Risk Level | Validation Evidence |
|---|---|---|---|---|---|---|:---:|:---:|:---:|---|
| **MIG-001** | `Identity` | Extract `roles`, `users`, `user_roles` to `mediconnect_identity` | None | < 2 min | None (Read-only copy with binlog replica) | None (Pure 1:1 schema replication) | **YES** | **YES** | LOW | Row count hash match |
| **MIG-002** | `Patient & Provider` | Extract departments and profile tables to `mediconnect_patient_provider` | MIG-001 | < 3 min | None (Read-only copy) | Decouple physical FK to `users` | **YES** | **YES** | LOW | Doctor profile count check |
| **MIG-003** | `Appointment` | Extract appointment & schedule tables to `mediconnect_appointment` | MIG-002 | < 5 min | None (Initial dump + replication) | Replace doctor/patient FKs with B-Tree indexes | **YES** | **YES** | MEDIUM | Concurrency test suite A-G |
| **MIG-004** | `Appointment` | Provision physical `outbox_events` table in `mediconnect_appointment` | MIG-003 | < 30 sec | None (`CREATE TABLE` is instant) | None (New table) | **YES** | **YES** | LOW | DDL catalog check |
| **MIG-005** | `Clinical` | Extract consultations, prescriptions, documents, audit logs to `mediconnect_clinical` | MIG-003 | < 5 min | None | Replace `appointment_id` FK with logical index | **YES** | **YES** | MEDIUM | SHA-256 document checksums |
| **MIG-006** | `Notification` | Finalize `mediconnect_notification` with `consumed_events` | MIG-001 | < 2 min | None | None | **YES** | **YES** | LOW | Deduplication unit tests |
| **MIG-007** | `Telehealth` | Finalize `mediconnect_telehealth` with `outbox_events` | MIG-003 | < 2 min | None | None | **YES** | **YES** | LOW | Webhook replay tests |
| **MIG-008** | `Billing` | Finalize `mediconnect_billing` with invoices, payments, refunds, transactions | MIG-003 | < 5 min | None | None | **YES** | **YES** | MEDIUM | Ledger balance invariant check |
| **MIG-009** | `Billing` | **Online DDL:** Replace global `UNIQUE(idempotency_key)` with `UNIQUE(patient_id, idempotency_key)` | MIG-008 | < 1 min | `ALGORITHM=INPLACE, LOCK=NONE` (Zero table lock) | None | **YES** | **YES** | MEDIUM | Cross-tenant collision test |
| **MIG-010** | `Monolith` | Drop legacy physical foreign keys on shared schema | MIG-001 to MIG-009 (14d stable) | < 5 min | Metadata lock during `ALTER TABLE ... DROP FOREIGN KEY` | None | **YES** (Via DDL re-add) | **YES** | HIGH | Slow query audit |

---

## 2. Reusable Operational Rollback Checklist & Runbook

This checklist must be executed by the designated Migration Incident Lead whenever an automated healthcheck fails or a rollback trigger condition is met during any migration wave.

### Phase 1: Pre-Migration Safeguards (T - 60 Minutes)
- [ ] **1.1. Health Status Verification:** Verify all 7 microservices report HTTP 200 on `/health/ready`.
- [ ] **1.2. Cafe POS Isolation Check:** Confirm `cafe-cloud-postgres` is running and healthy on port 5432.
- [ ] **1.3. Host Port 3306 Check:** Verify zero connections or active sessions exist against host port 3306.
- [ ] **1.4. Baseline Physical Snapshot:** Execute verified storage snapshot / LVM snapshot of MySQL data directory.
- [ ] **1.5. Logical Schema & Data Dump:** Export full `mysqldump` with `--single-transaction --master-data=2`.
- [ ] **1.6. Record Baseline Row Counts & Checksums:**
  ```sql
  SELECT 'users', COUNT(*) FROM users
  UNION ALL SELECT 'doctor_profiles', COUNT(*) FROM doctor_profiles
  UNION ALL SELECT 'appointments', COUNT(*) FROM appointments
  UNION ALL SELECT 'consultations', COUNT(*) FROM consultations
  UNION ALL SELECT 'invoices', COUNT(*) FROM invoices
  UNION ALL SELECT 'payments', COUNT(*) FROM payments;
  ```
- [ ] **1.7. Freeze Schema Changes:** Enforce DDL freeze on staging and production environments.

---

### Phase 2: In-Flight Monitoring & Rollback Triggers (T + 0 to T + 30 Minutes)

#### Mandatory Rollback Triggers (Any single condition mandates immediate rollback):
1. **Trigger A (Data Integrity Failure):** Any row count discrepancy or foreign key orphan detected post-migration.
2. **Trigger B (Service Degradation):** API error rate $> 0.5\%$ on critical endpoints (`/appointments/`, `/payments/`) over a 3-minute rolling window.
3. **Trigger C (Elevated Latency):** P99 response time $> 1500\text{ ms}$ sustained for $> 2\text{ minutes}$.
4. **Trigger D (Deadlock Spike):** MySQL error `1213 (ER_LOCK_DEADLOCK)` rate $> 5\text{ occurrences / minute}$.
5. **Trigger E (Data Loss / Corruption):** Any negative balance detected in `payments` or `invoices`.

---

### Phase 3: Fast-Rollback Execution Runbook

If any rollback trigger is breached:
1. **Step 1: Declare Rollback Event:** Announce rollback over incident channel; log timestamp.
2. **Step 2: Traffic Redirection (DNS / Ingress):**
   - Immediately route traffic away from the new service instance back to the previous stable baseline.
3. **Step 3: Database Connection Rollback:**
   - Revert microservice environment variable `DATABASE_URL` to point back to the fallback database.
   - Restart service containers (zero downtime via blue/green or rolling restart).
4. **Step 4: Execute Down-Migration DDL (If Applicable):**
   - For index migrations (e.g. MIG-009):
     ```sql
     ALTER TABLE payments DROP INDEX uq_payments_patient_idempotency, ALGORITHM=INPLACE, LOCK=NONE;
     ALTER TABLE payments ADD CONSTRAINT ix_payments_idempotency_key UNIQUE (idempotency_key), ALGORITHM=INPLACE, LOCK=NONE;
     ```
5. **Step 5: Post-Rollback Data Reconciliation:**
   - Query delta records created during the migration window using Outbox event logs.
   - Replay missing transactions to restore full data consistency.

---

### Phase 4: Post-Rollback Verification & Sign-Off
- [ ] **4.1. Endpoint Health:** Verify `/health/ready` returns 200 on all services.
- [ ] **4.2. Concurrency Smoke Test:** Execute Appointment and Billing automated integration test suites.
- [ ] **4.3. Data Invariant Check:** Verify financial balance invariants hold:
  ```sql
  SELECT payment_id, SUM(amount) AS total_refunded 
  FROM refunds WHERE status = 'succeeded' 
  GROUP BY payment_id 
  HAVING total_refunded > (SELECT amount FROM payments WHERE id = refunds.payment_id);
  -- Must return 0 rows
  ```
- [ ] **4.4. Stakeholder Sign-Off:** Migration Incident Lead confirms system stability and logs incident post-mortem.

