# Phase 8 Stage 2 — Billing Payment Idempotency Migration Design

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Database Architect & Financial Systems Security Specialist  

---

## 1. Problem Statement & Finding F-01 Analysis

In the current Billing Service schema (`services/billing-service/app/models/payment.py#L34`), the idempotency key is defined with a global table-wide unique constraint:
```python
idempotency_key = Column(String(128), unique=True, nullable=True, index=True)
```
On MySQL 8.4 InnoDB, this compiles to a single-column unique index:
```sql
UNIQUE KEY ix_payments_idempotency_key (idempotency_key)
```

### Risk & Vulnerability Assessment
1. **Cross-Tenant Key Collision Denial-of-Service:** While Stage 1B successfully prevented User B from reading User A's payment data (returning an HTTP 409 Conflict without data leakage), a malicious or accidental collision still blocks User B from completing their legitimate payment if they submit an idempotency key previously used by User A.
2. **Key Squatting Risk:** An attacker who knows or guesses client-side key generation formats (e.g., sequential keys `req-001`, `client-100`) could pre-register keys across invoices, blocking other patients from paying.
3. **Inappropriate Multi-Tenant Scope:** Payment operations are strictly bounded by patient and invoice ownership. A client idempotency key provided by Patient A should only enforce deduplication for Patient A.

---

## 2. Target Constraint Architecture

The recommended target architecture replaces the global unique constraint with a **tenant-scoped composite unique constraint**:
```sql
UNIQUE KEY uq_payments_patient_idempotency (patient_id, idempotency_key)
```

### Key Compatibility Evaluation
1. **Client-Supplied Keys:** If Patient A submits `key-2026-001` and Patient B submits `key-2026-001`, both transactions proceed independently and succeed without collision.
2. **Server-Generated Deterministic Keys:** Generated in `services/billing-service/app/services/payment_service.py#L87-L89`:
   ```python
   idempotency_key = (
       f"srv_inv_{invoice.id}_bal_{total_paid:.2f}_amt_{amount:.2f}_att_{failed_count}"
   )
   ```
   Because `invoice.id` is strictly owned by one `patient_id`, server-generated keys are already implicitly tenant-scoped. The composite unique index guarantees identical deterministic deduplication semantics.
3. **NULL Key Semantics in MySQL 8.4 InnoDB:** If a payment has `idempotency_key IS NULL`, MySQL InnoDB allows multiple `(patient_id, NULL)` tuples in a unique index per ANSI SQL-92 standards.

---

## 3. Duplicate Discovery & Data Hygiene

Before altering the database index in production, a validation query must verify whether any duplicates would violate the target constraint:

```sql
-- Query 1: Discover any existing (patient_id, idempotency_key) duplicates
SELECT 
    patient_id, 
    idempotency_key, 
    COUNT(*) AS occurrence_count,
    GROUP_CONCAT(id ORDER BY id ASC) AS payment_ids
FROM payments
WHERE idempotency_key IS NOT NULL
GROUP BY patient_id, idempotency_key
HAVING COUNT(*) > 1;
```

### Existing Data Compatibility Proof
Any table that satisfies a global unique constraint:
$$\forall (i, j), \quad \text{key}_i = \text{key}_j \implies i = j$$
trivially satisfies a composite subset constraint:
$$\forall (i, j), \quad (\text{patient}_i = \text{patient}_j \land \text{key}_i = \text{key}_j) \implies i = j$$
Therefore, **100% of existing historical data is mathematically compatible** with the target composite index. Zero data deduplication or cleanup is required prior to applying this index.

---

## 4. Online Migration Strategy & DDL

In production MySQL 8.4 InnoDB, modifying indexes on financial tables must follow an **Online DDL** procedure to avoid write locks and ensure zero downtime.

### Migration Step 1: Add New Composite Unique Index (Online DDL)
```sql
-- Step 1: Add composite unique index concurrently without table lock
ALTER TABLE payments
ADD CONSTRAINT uq_payments_patient_idempotency 
UNIQUE (patient_id, idempotency_key),
ALGORITHM = INPLACE, 
LOCK = NONE;
```

### Migration Step 2: Drop Legacy Table-Global Unique Index
```sql
-- Step 2: Drop legacy global unique index
ALTER TABLE payments
DROP INDEX ix_payments_idempotency_key,
ALGORITHM = INPLACE, 
LOCK = NONE;
```

### Migration Step 3: Add Secondary Lookup Index (Performance Optimization)
Because the old index on `idempotency_key` allowed queries by `idempotency_key` alone (without `patient_id`), and composite indexes `(patient_id, idempotency_key)` cannot be utilized by queries filtering solely on the second column, add a non-unique index on `idempotency_key` if global lookups are ever needed:
```sql
ALTER TABLE payments
ADD INDEX idx_payments_idempotency_key_lookup (idempotency_key),
ALGORITHM = INPLACE, 
LOCK = NONE;
```

---

## 5. Application Code & Repository Updates

### 5.1 Model Definition Update (`services/billing-service/app/models/payment.py`)
```python
class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # ... other columns ...
    patient_id = Column(Integer, nullable=False, index=True)
    idempotency_key = Column(String(128), nullable=True)

    __table_args__ = (
        # Scoped unique constraint replacing global unique index
        UniqueConstraint("patient_id", "idempotency_key", name="uq_payments_patient_idempotency"),
        Index("idx_payments_idempotency_key", "idempotency_key"),
    )
```

### 5.2 Repository Lookup Update (`services/billing-service/app/repositories/payment_repository.py`)
Update idempotency lookup methods to accept `patient_id`:
```python
def get_by_idempotency_key_and_patient(self, idempotency_key: str, patient_id: int) -> Optional[Payment]:
    return (
        self.db.query(Payment)
        .filter(Payment.idempotency_key == idempotency_key, Payment.patient_id == patient_id)
        .first()
    )
```

---

## 6. Concurrent Request Behavior & Rollback Plan

### Concurrent Request Lifecycle Under Composite Uniqueness
1. **Thread 1 (Patient 25, Key K):** Inserts PENDING payment intent with `(25, K)`. Commits intent.
2. **Thread 2 (Patient 25, Key K):** Attempts concurrent insert with `(25, K)`. MySQL InnoDB detects composite duplicate and raises error `1062 (Duplicate entry '25-K' for key 'uq_payments_patient_idempotency')`.
3. **Application Recovery:** Catches `IntegrityError`, calls `self.db.rollback()`, queries intent by `(K, patient_id=25)`, and returns existing payment intent without error.
4. **Thread 3 (Patient 99, Key K):** Inserts PENDING payment intent with `(99, K)`. Succeeds without conflict because `(99, K) != (25, K)`.

### Rollback Strategy
If an unforeseen application defect occurs following index migration:
```sql
-- Emergency Rollback DDL
ALTER TABLE payments
ADD CONSTRAINT ix_payments_idempotency_key UNIQUE (idempotency_key),
ALGORITHM = INPLACE, LOCK = NONE;

ALTER TABLE payments
DROP INDEX uq_payments_patient_idempotency,
ALGORITHM = INPLACE, LOCK = NONE;
```
*(Note: Rollback is only possible if no cross-tenant duplicate keys were inserted while the composite constraint was active).*

