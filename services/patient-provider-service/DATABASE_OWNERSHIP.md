# Patient & Provider Service — Database Ownership & Dependency Matrix

---

## 1. Exclusive Table Ownership

The `patient-provider-service` possesses **exclusive write ownership** over exactly 7 tables:

| Table Name | Entity | Primary Key | Description |
|---|---|---|---|
| `departments` | `Department` | `id BIGINT AUTO_INCREMENT` | Hospital clinical departments |
| `specialities` | `Speciality` | `id BIGINT AUTO_INCREMENT` | Clinical specialities belonging to departments |
| `patient_profiles` | `PatientProfile` | `id BIGINT AUTO_INCREMENT` | Patient demographics and baseline health records |
| `doctor_profiles` | `DoctorProfile` | `id BIGINT AUTO_INCREMENT` | Doctor clinical credentials, fees, and bio |
| `doctor_specialities` | `DoctorSpeciality` | `id BIGINT AUTO_INCREMENT` | Doctor-to-speciality M2M association |
| `receptionist_profiles` | `ReceptionistProfile` | `id BIGINT AUTO_INCREMENT` | Front-desk receptionist staff details |
| `admin_profiles` | `AdminProfile` | `id BIGINT AUTO_INCREMENT` | Administrator governance and audit details |

---

## 2. Cross-Service Foreign Key Dependencies

During the transitional architecture (shared MySQL database), existing physical foreign keys are preserved. In the target microservices state, these represent **logical cross-service references**:

| Owning Table | Foreign Key Column | Target Table | Target Service | Handling Pattern |
|---|---|---|---|---|
| `patient_profiles` | `user_id` | `users(id)` | `identity-service` | Stored as integer reference; verified via Bearer token claims. |
| `doctor_profiles` | `user_id` | `users(id)` | `identity-service` | Stored as integer reference; verified via Bearer token claims. |
| `receptionist_profiles` | `user_id` | `users(id)` | `identity-service` | Stored as integer reference; verified via Bearer token claims. |
| `admin_profiles` | `user_id` | `users(id)` | `identity-service` | Stored as integer reference; verified via Bearer token claims. |

### Downstream Foreign Keys from Other Microservices (Reference Only)
The following tables in other services point into `patient-provider-service`:
- `doctor_schedules.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `appointment-service`)
- `doctor_breaks.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `appointment-service`)
- `doctor_holidays.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `appointment-service`)
- `doctor_unavailable_periods.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `appointment-service`)
- `appointments.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `appointment-service`)
- `appointments.patient_id` $\rightarrow$ `patient_profiles(id)` (Owned by `appointment-service`)
- `consultations.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `clinical-service`)
- `consultations.patient_id` $\rightarrow$ `patient_profiles(id)` (Owned by `clinical-service`)
- `prescriptions.doctor_id` $\rightarrow$ `doctor_profiles(id)` (Owned by `clinical-service`)
- `prescriptions.patient_id` $\rightarrow$ `patient_profiles(id)` (Owned by `clinical-service`)

---

## 3. Least-Privilege Database Grants

The service connects using dedicated account `mediconnect_provider_user`:
```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.departments TO 'mediconnect_provider_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.specialities TO 'mediconnect_provider_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.patient_profiles TO 'mediconnect_provider_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.doctor_profiles TO 'mediconnect_provider_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.doctor_specialities TO 'mediconnect_provider_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.receptionist_profiles TO 'mediconnect_provider_user'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON mediconnect.admin_profiles TO 'mediconnect_provider_user'@'%';

-- Read-only grant on Identity tables during transitional phase if direct FK verification is required
GRANT SELECT ON mediconnect.users TO 'mediconnect_provider_user'@'%';
```
No `DROP`, `ALTER`, or `CREATE TABLE` privileges are granted in production.
