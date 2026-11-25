# Phase 7 Master Database Design & Coexistence Architecture

**Project:** MediConnect  
**Phase:** 7 (Master Microservices Completion)  
**Database:** Transitional Shared MySQL 8.4 (`mediconnect_db`)  
**ORM:** SQLAlchemy 2.0  
**Services Enrolled:**
1. Identity Service (Port 8001)
2. Patient & Provider Service (Port 8002)
3. Appointment Service (Port 8003)
4. Clinical Service (Port 8004)
5. Notification Service (Port 8005)
6. Telehealth Service (Port 8006)
7. Billing Service (Port 8007)

---

## 1. Executive Summary & Coexistence Model

During the transitional decomposition of MediConnect from a monolithic Django application to microservices, the system employs a **Single Database, Logical Schema Separation** pattern.

Under this pattern:
- All services connect to the same underlying MySQL 8.4 instance.
- **Physical Ownership:** Each physical table is assigned to exactly **one** owning microservice. No service executes writes, schema modifications, or direct ORM joins on tables owned by another service.
- **Cross-Service Integrity:** Physical Foreign Key constraints between separate microservice domains are eliminated in favor of application-level references using primary key integers and UUIDs, validated over authenticated internal APIs (`X-Internal-Service-Key`).
- **Safety Invariant:** In accordance with Phase 7 instructions, zero live DDL or migration scripts were executed against the transitional MySQL database during development. All schema verifications and integrations are tested in memory using isolated SQLite instances (`StaticPool`).

---

## 2. Master Table Inventory: Physical vs Logical

```mermaid
erDiagram
    %% Identity Domain
    users ||--o{ patient_profiles : owns
    users ||--o{ doctor_profiles : owns
    
    %% Patient & Provider Domain
    doctor_profiles ||--o{ doctor_schedules : defines
    doctor_profiles ||--o{ doctor_breaks : defines
    doctor_profiles ||--o{ doctor_holidays : defines
    
    %% Appointment Domain
    appointments }|--|| users : references
    
    %% Clinical Domain
    consultations }|--|| appointments : links
    consultations ||--o{ consultation_amendments : tracks
    consultations ||--o{ prescriptions : orders
    prescriptions ||--o{ prescription_items : contains
    prescriptions ||--o{ prescription_documents : archives
    consultations ||--o{ clinical_audit_logs : audits
    
    %% Notification Domain
    notifications }|--|| users : alerts
    
    %% Telehealth Domain (Logical)
    telehealth_sessions }|--|| appointments : provisions
    telehealth_sessions ||--o{ session_participants : includes
    telehealth_sessions ||--o{ session_events : records
    
    %% Billing Domain (Logical)
    invoices }|--|| appointments : bills
    invoices ||--o{ invoice_items : contains
    invoices ||--o{ payments : collects
    payments ||--o{ refunds : refunds
    invoices ||--o{ transactions : logs
```

### Table Classification Matrix

| Table Name | Physical in MySQL 8.4? | Owning Microservice | Primary Key | Description / Purpose |
|---|:---:|---|---|---|
| `users` | **YES** | Identity (8001) | `id` (INT) | Core user accounts, auth hashes, roles |
| `patient_profiles` | **YES** | Patient & Provider (8002) | `id` (INT) | Patient demographic & clinical profiles |
| `doctor_profiles` | **YES** | Patient & Provider (8002) | `id` (INT) | Doctor medical licensing, specialization |
| `doctor_schedules` | **YES** | Patient & Provider (8002) | `id` (INT) | Weekly recurring availability windows |
| `doctor_breaks` | **YES** | Patient & Provider (8002) | `id` (INT) | Daily rest intervals & lunch breaks |
| `doctor_holidays` | **YES** | Patient & Provider (8002) | `id` (INT) | Doctor planned time off & clinic holidays |
| `appointments` | **YES** | Appointment (8003) | `id` (INT) | Scheduled patient-doctor consultations |
| `consultations` | **YES** | Clinical (8004) | `id` (INT) | Immutable medical consultation encounters |
| `consultation_amendments` | **YES** | Clinical (8004) | `id` (INT) | Formal addenda to concluded consultations |
| `prescriptions` | **YES** | Clinical (8004) | `id` (INT) | Medical prescription headers |
| `prescription_items` | **YES** | Clinical (8004) | `id` (INT) | Itemized medications, dosages, frequency |
| `prescription_documents` | **YES** | Clinical (8004) | `id` (INT) | Cryptographic SHA-256 PDF document proofs |
| `clinical_audit_logs` | **YES** | Clinical (8004) | `id` (INT) | Append-only clinical audit history |
| `notifications` | **YES** | Notification (8005) | `id` (INT) | Outbound alerts, status, channels |
| `notification_templates` | Logical / Proposed | Notification (8005) | `id` (INT) | Reusable localized notification templates |
| `notification_preferences`| Logical / Proposed | Notification (8005) | `id` (INT) | User channel preferences & opt-outs |
| `notification_delivery_attempts` | Logical / Proposed | Notification (8005) | `id` (INT) | Dispatch retry telemetry & vendor IDs |
| `telehealth_sessions` | Logical / Proposed | Telehealth (8006) | `id` (INT) | Virtual room metadata & lifecycle state |
| `session_participants` | Logical / Proposed | Telehealth (8006) | `id` (INT) | Authorized room participants & join times |
| `session_events` | Logical / Proposed | Telehealth (8006) | `id` (INT) | Room connection events & audit records |
| `invoices` | Logical / Proposed | Billing (8007) | `id` (INT) | Financial invoice headers & totals |
| `invoice_items` | Logical / Proposed | Billing (8007) | `id` (INT) | Itemized billing items & unit charges |
| `payments` | Logical / Proposed | Billing (8007) | `id` (INT) | Payment charges & gateway transaction IDs |
| `refunds` | Logical / Proposed | Billing (8007) | `id` (INT) | Payment refunds & adjustment reasons |
| `transactions` | Logical / Proposed | Billing (8007) | `id` (INT) | Immutable financial ledger records |

---

## 3. Cross-Service Boundaries & Reference Invariants

1. **Appointments Domain Independence:**
   - Neither Clinical Service, Telehealth Service, nor Billing Service directly mutates `appointments`.
   - When Clinical Service completes a consultation, it notifies Appointment Service over `POST /api/v1/internal/appointments/{id}/clinical-status`.
   - When Telehealth Service or Billing Service validates an appointment, it queries `GET /api/v1/internal/appointments/{id}` with `X-Internal-Service-Key`.
2. **Clinical Privacy Boundary:**
   - Telehealth and Billing schemas contain **zero** clinical fields (no diagnostic ICD-10 codes, no clinical notes, no drug formulations).
   - Medical confidentiality is guaranteed at the architectural data layer.
3. **Financial Precision:**
   - All monetary fields in `invoices`, `invoice_items`, `payments`, `refunds`, and `transactions` are strictly defined as `NUMERIC(10, 2)` mapped to Python `Decimal`.

---

## 4. DBA Migration Roadmap

For future production database migration, the proposed logical tables for Notification, Telehealth, and Billing can be created sequentially using the documented DDL scripts:
1. `docs/architecture/NOTIFICATION_SERVICE_DATABASE_MAPPING.md`
2. `docs/architecture/TELEHEALTH_SERVICE_DATABASE_MAPPING.md`
3. `docs/architecture/BILLING_SERVICE_DATABASE_MAPPING.md`

