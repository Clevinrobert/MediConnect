# Appointment Service — Concurrency Design & Double-Booking Prevention

## 1. Concurrency Problem Definition

In an online medical consultation platform, multiple actors (patients booking online, receptionists scheduling over phone, administrators assigning slots) may attempt to book the exact same doctor at the exact same date and time interval simultaneously.

### The MySQL InnoDB Constraint Limitation
MySQL InnoDB does not support partial or conditional unique indexes (e.g. `CREATE UNIQUE INDEX ... WHERE status != 'CANCELLED'`). A traditional table-level unique index on `(doctor_id, appointment_date, start_time)` would prevent a patient from re-booking a slot that was previously cancelled!

Therefore, slot exclusivity and race condition prevention **must be enforced at the transactional row-locking level** in the microservice application architecture.

---

## 2. Pessimistic Locking Protocol (`SELECT ... FOR UPDATE`)

To achieve complete zero-loss serialization without dirty reads or phantom bookings:

1. **Transaction Encapsulation:** Every booking, rescheduling, and status modification executes within an explicit database transaction context (`with db.begin_nested() if db.in_transaction() else db.begin():`).
2. **Resource Row Lock Target (DoctorProfile):**
   - In alignment with the original monolith (`MediConnect-main/backend/shared/services/appointment_service.py:66`), the service acquires an exclusive row lock on the attending doctor's `DoctorProfile` row using SQLAlchemy's `with_for_update()`:
     ```python
     # Acquire row-level exclusive lock on the doctor's profile row
     doctor = db.execute(
         select(DoctorProfile)
         .where(DoctorProfile.id == doctor_id, DoctorProfile.is_active == True)
         .with_for_update()
     ).scalar_one_or_none()
     ```
   - **Architectural Note (Cross-Service Coupling):** `DoctorProfile` is an entity owned by Patient & Provider Service (`doctor_profiles`). In the current transitional shared-database architecture, locking this row guarantees mutual exclusion across all appointments for that doctor. In Phase 7 (final microservice decoupling), distributed locking (e.g. Redis Redlock) or internal slot locking on `doctor_schedules` will replace this.
3. **Availability & Overlap Verification:**
   Inside the lock boundary, the service queries all active appointments for that doctor on that date:
   ```python
   # Exclude CANCELLED appointments, lock existing active booking if found
   conflict_stmt = (
       select(Appointment)
       .where(
           Appointment.doctor_id == doctor_id,
           Appointment.appointment_date == appointment_date,
           Appointment.status != "CANCELLED",
           Appointment.start_time < end_time,
           Appointment.end_time > start_time
       )
       .with_for_update()
   )
   ```
4. **Immediate Conflict Rejection:**
   If any non-cancelled overlapping appointment exists, the transaction raises `AppointmentConflictError`, rolling back all changes and returning HTTP 409 Conflict.
5. **Commit:**
   If no collision exists, the new appointment record is flushed, the transaction commits, and the exclusive row lock is released.

---

## 3. Rescheduling Multi-Doctor Lock Ordering

Rescheduling an appointment between different doctors (or across time slots) requires locking multiple resources:
- The existing appointment row
- The original doctor's profile
- The destination doctor's profile

### Deadlock Elimination via Ascending Lock Ordering
If Patient A reschedules from Doctor 1 to Doctor 2, while Patient B simultaneously reschedules from Doctor 2 to Doctor 1, an un-ordered locking strategy would cause an InnoDB cyclic deadlock (AB-BA lock inversion).

**MediConnect Ascending Ordering Invariant:**
```python
# Sort doctor IDs deterministically in ascending numerical order
doc_ids_to_lock = sorted(list(set([old_doc_id, target_doc_id])))

for doc_id in doc_ids_to_lock:
    db.execute(
        select(DoctorProfile)
        .where(DoctorProfile.id == doc_id, DoctorProfile.is_active == True)
        .with_for_update()
    )
```
Because both concurrent transactions acquire locks in strictly identical numerical order (`Doctor 1` then `Doctor 2`), cyclic deadlocks between doctors are mathematically eliminated.

---

## 4. Deadlock Retry Decorator (`@retry_on_deadlock`)

Even with deterministic lock ordering, high concurrency can experience transient lock waits or serialization anomalies.

The Appointment Service equips all transactional mutation entry points with an automated retry decorator (`src/services/concurrency.py`):
- Catches `OperationalError` / `DBAPIError` with MySQL error codes `1213` (ER_LOCK_DEADLOCK) and `1205` (ER_LOCK_WAIT_TIMEOUT).
- **Session Reset:** Before retrying, the decorator explicitly calls `session.rollback()` and `session.expire_all()`, ensuring the session transaction is reset to prevent `PendingRollbackError`.
- **Randomized Jitter:** Retries with exponential backoff and randomized jitter to prevent competing workers from synchronized retry collisions:
  $$T_{\text{wait}} = \text{base\_delay} \times 2^{\text{attempt}-1} + \text{random\_jitter}$$
- Defaults to 3 retry attempts before raising the original exception.

---

## 5. Automated Concurrency Test Coverage

Concurrency verification is structured across two dedicated test modules:
1. `tests/test_concurrency_race.py`:
   - Category A Unit Tests: Verifies transaction rollback, deadlock retry with session rollback, lock timeout recovery, non-retryable exception propagation, and duplicate record prevention.
   - Category B SQLite API Tests: Verifies same-slot collision rejection (201 -> 409), overlapping interval collision rejection (201 -> 409), receptionist vs patient booking collision, and reschedule destination collision.
2. `tests/test_mysql_concurrency.py`:
   - Categories C & D: Multi-threaded MySQL 8.4 tests using independent DB sessions and connections without client-side locks, verifying true InnoDB row-locking contention against an isolated MySQL instance.
