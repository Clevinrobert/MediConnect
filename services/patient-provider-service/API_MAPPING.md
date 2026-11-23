# Patient & Provider Service — API Mapping

This document maps all REST endpoints exposed by `patient-provider-service` to their corresponding monolithic legacy routes.

---

## 1. Clinical Departments & Specialities

| Method | Endpoint | Authorization | Description | Monolith Equivalent |
|---|---|---|---|---|
| `GET` | `/api/v1/departments` | Public / Authenticated | Lists clinical departments with active/query filters | `/api/v1/departments` |
| `GET` | `/api/v1/departments/{id}` | Public / Authenticated | Retrieves department details with specialities and HOD | `/api/v1/departments/{id}` |
| `POST` | `/api/v1/departments` | `ADMIN` | Creates new department | `/api/v1/departments` |
| `PUT` | `/api/v1/departments/{id}` | `ADMIN` | Updates department metadata and HOD | `/api/v1/departments/{id}` |
| `PATCH` | `/api/v1/departments/{id}/status` | `ADMIN` | Toggles department active status | `/api/v1/departments/{id}/status` |
| `GET` | `/api/v1/specialities` | Public / Authenticated | Lists specialities filtered by department | `/api/v1/specialities` |
| `GET` | `/api/v1/specialities/{id}` | Public / Authenticated | Retrieves speciality details | `/api/v1/specialities/{id}` |
| `POST` | `/api/v1/specialities` | `ADMIN` | Creates new speciality | `/api/v1/specialities` |
| `PUT` | `/api/v1/specialities/{id}` | `ADMIN` | Updates speciality metadata | `/api/v1/specialities/{id}` |

---

## 2. Doctor Directory & Management

| Method | Endpoint | Authorization | Description | Monolith Equivalent |
|---|---|---|---|---|
| `GET` | `/api/v1/doctors` | Public / Authenticated | Searches doctor directory with department, speciality, telehealth filters | `/api/v1/doctors` |
| `GET` | `/api/v1/doctors/me` | `DOCTOR` | Authenticated doctor retrieves full credentials and profile | `/api/v1/doctors/me` |
| `PUT` | `/api/v1/doctors/me` | `DOCTOR` | Authenticated doctor updates bio, qualifications, fee, telehealth | `/api/v1/doctors/me` |
| `GET` | `/api/v1/doctors/{id}` | Public / Authenticated | Retrieves public doctor profile | `/api/v1/doctors/{id}` |
| `POST` | `/api/v1/doctors` | `ADMIN` | Provisions doctor profile with department and specialities | `/api/v1/admin/doctors` |
| `PUT` | `/api/v1/doctors/{id}` | `ADMIN` | Updates doctor profile and clinical metadata | `/api/v1/admin/doctors/{id}` |
| `POST` | `/api/v1/doctors/{id}/specialities` | `ADMIN` | Assigns or replaces doctor clinical specialities | `/api/v1/admin/doctors/{id}/specialities` |

---

## 3. Patient Profiles

| Method | Endpoint | Authorization | Description | Monolith Equivalent |
|---|---|---|---|---|
| `GET` | `/api/v1/patients/me` | `PATIENT` | Authenticated patient retrieves personal demographics and medical summary | `/api/v1/patients/me` |
| `PUT` | `/api/v1/patients/me` | `PATIENT` | Authenticated patient updates demographics and emergency contact | `/api/v1/patients/me` |
| `GET` | `/api/v1/patients` | `DOCTOR`, `ADMIN`, `RECEPTIONIST` | Lists patient profiles with pagination | `/api/v1/patients` |
| `GET` | `/api/v1/patients/{id}` | Self (`PATIENT`), `DOCTOR`, `ADMIN`, `RECEPTIONIST` | Retrieves patient profile by primary key | `/api/v1/patients/{id}` |
| `GET` | `/api/v1/patients/user/{user_id}` | Self (`PATIENT`), `DOCTOR`, `ADMIN`, `RECEPTIONIST` | Retrieves patient profile by cross-service user ID | `/api/v1/patients/user/{user_id}` |
| `POST` | `/api/v1/patients` | Self (`user_id`), `ADMIN`, `RECEPTIONIST` | Creates patient profile | `/api/v1/patients` |

---

## 4. Receptionist & Administrator Staff Profiles

| Method | Endpoint | Authorization | Description | Monolith Equivalent |
|---|---|---|---|---|
| `GET` | `/api/v1/receptionists/me` | `RECEPTIONIST` | Retrieves authenticated receptionist profile | `/api/v1/receptionists/me` |
| `GET` | `/api/v1/receptionists/{id}` | `ADMIN` | Retrieves receptionist profile by ID | `/api/v1/admin/receptionists/{id}` |
| `POST` | `/api/v1/receptionists` | `ADMIN` | Provisions receptionist profile | `/api/v1/admin/receptionists` |
| `PUT` | `/api/v1/receptionists/{id}` | `ADMIN` | Updates receptionist profile | `/api/v1/admin/receptionists/{id}` |
| `GET` | `/api/v1/admins/me` | `ADMIN` | Retrieves authenticated admin governance profile | `/api/v1/admins/me` |
| `GET` | `/api/v1/admins/{id}` | `ADMIN` | Retrieves admin profile by ID | `/api/v1/admin/admins/{id}` |
| `POST` | `/api/v1/admins` | `ADMIN` | Provisions admin profile | `/api/v1/admin/admins` |
| `PUT` | `/api/v1/admins/{id}` | `ADMIN` | Updates admin profile | `/api/v1/admin/admins/{id}` |

---

## 5. Health & Readiness Probes

| Method | Endpoint | Authorization | Description |
|---|---|---|---|
| `GET` | `/health` | None | Kubernetes liveness probe |
| `GET` | `/health/ready` | None | Kubernetes readiness probe (validates database socket) |
| `GET` | `/api/v1/health` | None | Versioned liveness probe |
| `GET` | `/api/v1/health/ready` | None | Versioned readiness probe |
