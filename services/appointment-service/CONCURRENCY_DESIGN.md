# Appointment Service — Concurrency Design & Double-Booking Prevention

## 1. Concurrency Problem Definition

In an online medical consultation platform, multiple actors (patients booking online, receptionists scheduling over phone, administrators assigning slots) may attempt to book the exact same doctor at the exact same date and time interval simultaneously.

### The MySQL InnoDB Constraint Limitation
MySQL InnoDB does not support partial or conditional unique indexes (e.g. `CREATE UNIQUE INDEX ... WHERE status != 'CANCELLED'`). A traditional table-level unique index on `(doctor_id, appointment_date, start_time)` would prevent a patient from re-booking a slot that was previously cancelled!

Therefore, slot exclusivity and race condition prevention **must be enforced at the transactional row-locking level** in the microservice application architecture.

---

## 2. Pessimistic Locking Protocol (`SELECT ... FOR UPDATE`)

To achieve complete zero-loss serialization without dirty reads or phantom bookings:

1. **Transaction Encapsulation:** Every booking, rescheduling, and status modification executes within an explicit database transaction context (`db.begin()` or atomic session block).
2. **Resource Row Lock:**
   - Before evaluating appointment slot availability, the service acquires an exclusive row lock on the target doctor's recurring schedule record using SQLAlchemy's `with_for_update()`:
     ```python
     # Acquire row-level exclusive lock on the doctor's schedule row
     sched_query = select(DoctorSchedule).where(
         DoctorSchedule.doctor_id == doctor_id,
         DoctorSchedule.day_of_week == weekday,
         DoctorSchedule.is_active == True
     ).with_for_update()
     ```
   - If SQLite fallback is active (which ignores `with_for_update()`), transactional table serialization and in-memory test barriers ensure integrity.
3. **Availability & Overlap Verification:**
   Inside the lock boundary, the service queries all active appointments for that doctor on that date:
   ```python
   # Exclude CANCELLED appointments
   active_query = select(Appointment).where(
       Appointment.doctor_id == doctor_id,
       Appointment.appointment_date == appt_date,
       Appointment.status != "CANCELLED",
       Appointment.start_time < new_end_time,
       Appointment.end_time > new_start_time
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
- The original doctor's schedule
- The destination doctor's schedule

### Deadlock Elimination via Ascending Lock Ordering
If Patient A reschedules from Doctor 1 to Doctor 2, while Patient B simultaneously reschedules from Doctor 2 to Doctor 1, an un-ordered locking strategy would cause an InnoDB cyclic deadlock (AB-BA lock inversion).

**MediConnect Ascending Ordering Invariant:**
```python
# Sort doctor IDs deterministically to prevent cyclic lock inversions
doc_ids = sorted([existing_appt.doctor_id, target_doctor_id])

for d_id in doc_ids:
    db.execute(
        select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == d_id,
            DoctorSchedule.day_of_week == target_weekday,
            DoctorSchedule.is_active == True
        ).with_for_update()
    )
```
Because both concurrent transactions acquire locks in strictly identical numerical order (`Doctor 1` then `Doctor 2`), deadlock cycles are mathematically impossible.

---

## 4. Deadlock Retry Decorator (`@retry_on_deadlock`)

Even with deterministic lock ordering, complex database workloads under high concurrency can experience transient lock waits or serialization anomalies.

The Appointment Service equips all transactional mutation entry points with an automated retry decorator:
- Catches `OperationalError` / `DBAPIError` with MySQL error codes `1213` (ER_LOCK_DEADLOCK) and `1205` (ER_LOCK_WAIT_TIMEOUT).
- Automatically rolls back the poisoned session.
- Retries with exponential backoff and randomized jitter:
  $$T_{\text{wait}} = \text{base\_delay} \times 2^{\text{attempt}} + \text{random\_jitter}$$
- Defaults to 3 retry attempts before returning a clean 503 / 409 response to the client.

---

## 5. Automated Multi-Threaded Verification

The concurrency design has been validated against real multi-threaded race conditions in `tests/test_concurrency_race.py`:
- **Simultaneous Double Booking Race:** 2 parallel threads simultaneously attempting to book the exact same slot; exactly 1 succeeds with 201 Created, while the competing thread receives 409 Conflict.
- **Concurrent Rescheduling Race:** 2 parallel threads attempting to reschedule different appointments into the same destination slot; exactly 1 succeeds, other receives 409 Conflict.
- **Zero Dirty Rows on Rollback:** Forced error during booking verifies that uncommitted data is completely rolled back with 0 residual records.
