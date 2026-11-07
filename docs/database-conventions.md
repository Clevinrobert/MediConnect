# MediConnect Database Conventions & Management

This document defines database standards, authoritative schema ownership, migration workflows, and operational best practices for MediConnect.

---

## 1. Engine & Environment

- **Database Engine**: MySQL 8.0+
- **Storage Engine**: InnoDB (Strict ACID transactions & foreign key referential integrity)
- **Default Character Set**: `utf8mb4`
- **Default Collation**: `utf8mb4_unicode_ci`
- **Database Name**: `mediconnect`

---

## 2. Authoritative Schema Ownership Rule

> **RULE**: **Django ORM and Django migrations are the single authoritative schema-management mechanism.**  
> - FastAPI, test runners, and background utilities must interact with this single unified schema.  
> - No secondary migration systems (such as Alembic, Flyway, or Liquibase) are permitted.  
> - Direct DDL modifications in production without corresponding Django migrations are prohibited.

---

## 3. Core Database Tables (Foundation Phase)

### `users`
- Primary identity table storing credentials, contact info, and status flags.
- Password hashes use PBKDF2-SHA256.

### `roles`
- Canonical hospital roles: `PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`.
- Unique constraint on `role_name`.

### `user_roles`
- Intermediate audit table establishing many-to-many relationships between `users` and `roles`.
- Unique compound key: `UNIQUE (user_id, role_id)`.
- Foreign keys with `ON DELETE CASCADE`.

---

## 3.1. Clinical Taxonomy & Profile Tables (Phase 2)

- `departments`: Hospital clinical departments with unique `code` and `name`.
- `specialities`: Medical specialities mapped to parent departments (`ON DELETE CASCADE`).
- `patient_profiles`: 1-to-1 extension of `users` with demographic and confidential health history.
- `doctor_profiles`: 1-to-1 extension of `users` with license number, fees, qualifications, bio, and telehealth toggle.
- `doctor_specialities`: Many-to-many intermediate mapping doctors to multiple specialities.
- `receptionist_profiles`: 1-to-1 extension of `users` for front-desk staff ID and station location.

---

## 3.2. Doctor Availability & Appointment Tables (Phase 3)

- `doctor_schedules`: Regular weekly shifts by weekday (0=Mon to 6=Sun), start/end time, and slot duration.
- `doctor_breaks`: Scheduled breaks (e.g. lunch) during working hours, excluding slots from booking.
- `doctor_holidays`: Full-day closures or leaves with unique constraint `UNIQUE (doctor_id, holiday_date)`.
- `doctor_unavailable_periods`: Specific date-time ranges blocking slot calculation.
- `appointments`: Patient-doctor clinical bookings with type (`IN_PERSON`, `TELEHEALTH`) and status (`CONFIRMED`, `COMPLETED`, `CANCELLED`, `NO_SHOW`). Indexed on `(doctor_id, appointment_date, status)` and `(patient_id, status)`. Atomic transactions prevent overlapping confirmed bookings.


---

## 4. Schema Change Workflow for Developers

When implementing new modules (e.g., appointments, doctor schedules, prescriptions), follow this sequence:

1. **Modify or Add Django Models**:
   Define new models or modify existing ones within `backend/django_app/apps/{module}/models.py`.
2. **Generate Migration Files**:
   ```powershell
   python backend\django_app\manage.py makemigrations
   ```
3. **Review Generated Migration Script**:
   Inspect the newly generated file in `migrations/` to verify column types, constraints, and index definitions.
4. **Apply Migration Locally**:
   ```powershell
   python backend\django_app\manage.py migrate
   ```
5. **Update Shared Layer & API Schemas**:
   Update Pydantic models in `backend/fastapi_app/schemas/` to reflect new table fields.
6. **Include Migration in Pull Request**:
   Commit migration files into Git along with your feature code.

---

## 5. Database Backup Guidance

For local or on-premises production backups using MySQL CLI:

```powershell
# Export full database dump
mysqldump -u root -p --single-transaction --quick --routines --triggers mediconnect > mediconnect_backup.sql

# Restore from backup
mysql -u root -p mediconnect < mediconnect_backup.sql
```

