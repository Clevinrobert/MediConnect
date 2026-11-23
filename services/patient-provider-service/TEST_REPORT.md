# Patient & Provider Service — Automated Test Report

**Service Name:** `patient-provider-service`  
**Execution Timestamp:** 2026-11-23T13:46:08Z  
**Branch:** `feature/patient-provider-service`  
**Test Framework:** Pytest 9.2.0 (Python 3.14.6)  
**Total Tests:** 43  
**Passed:** 43 (100%)  
**Failed:** 0  
**Errors:** 0  

---

## 1. Executive Summary

The automated test suite for `patient-provider-service` verifies end-to-end functionality across all 7 owned tables, security policies, token verifications, role-based access control (RBAC), patient data isolation, role-specific response schemas (receptionist clinical masking), and Kubernetes health probes.

All tests were executed against an isolated SQLite test database harness (`mediconnect_provider_test.sqlite3`) in temporary storage. **Zero connections or queries were made to the live or development MySQL database**, preserving schema integrity and migration history.

---

## 2. Test Execution Details by Domain

### 2.1. Health & Kubernetes Probes (`test_health.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_health_check_liveness` | **PASSED** | Liveness probe `/health` returns 200 OK with service metadata and UTC timestamp. |
| `test_readiness_probe_success` | **PASSED** | Readiness probe `/health/ready` executes live DB ping (`SELECT 1`) and returns 200 OK. |
| `test_v1_health_routes` | **PASSED** | Validates health route under `/api/v1/health` prefix for backwards compatibility. |

### 2.2. Clinical Departments (`test_departments.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_list_departments_public` | **PASSED** | Public listing of active departments without authentication requirement. |
| `test_get_department_by_id` | **PASSED** | Retrieves department details with nested specialities array by primary key. |
| `test_get_department_not_found` | **PASSED** | Returns 404 Not Found for non-existent department ID. |
| `test_create_department_admin` | **PASSED** | Administrator provisioning of new hospital clinical department. |
| `test_create_department_forbidden_for_patient` | **PASSED** | Enforces 403 Forbidden when patient attempts administrative department creation. |
| `test_create_department_duplicate_code_conflict` | **PASSED** | Enforces 409 Conflict when attempting to register duplicate department code (`CARD`). |
| `test_update_department_admin` | **PASSED** | Administrator updates department name, description, and metadata. |
| `test_toggle_department_status` | **PASSED** | Administrator deactivates department (`is_active=False`) and verifies filtering. |

### 2.3. Clinical Specialities (`test_specialities.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_list_specialities_public` | **PASSED** | Public listing of clinical specialities across the institution. |
| `test_list_specialities_filter_by_department` | **PASSED** | Queries specialities filtered by parent `department_id`. |
| `test_get_speciality_by_id` | **PASSED** | Retrieves speciality details by primary key. |
| `test_get_speciality_not_found` | **PASSED** | Returns 404 Not Found for non-existent speciality ID. |
| `test_create_speciality_admin` | **PASSED** | Administrator creates new speciality linked to valid department. |
| `test_create_speciality_invalid_department` | **PASSED** | Rejects speciality creation with 400 Bad Request when `department_id` is invalid. |
| `test_create_speciality_forbidden_for_doctor` | **PASSED** | Enforces 403 Forbidden when clinician attempts speciality creation. |
| `test_update_speciality_admin` | **PASSED** | Administrator updates speciality metadata. |

### 2.4. Patient Profiles, Role-Specific Schemas & Isolation (`test_patients.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_get_my_patient_profile_creates_if_not_present` | **PASSED** | Auto-provisions baseline profile upon patient's first `/patients/me` access. |
| `test_patient_can_access_own_full_profile` | **PASSED** | Patient updates and receives full profile including `medical_history_summary`. |
| `test_patient_cannot_access_other_patient_profile` | **PASSED** | **CRITICAL ISOLATION:** Patient 202 is blocked with 403 Forbidden when attempting to view Patient 203's medical profile by ID or user_id. |
| `test_receptionist_can_access_permitted_administrative_demographics` | **PASSED** | Receptionist can access demographics and contact information (phone, address, emergency contact) for triage. |
| `test_receptionist_cannot_receive_medical_history_summary` | **PASSED** | **CRITICAL SECURITY:** Receptionist responses return `PatientAdministrativeProfileSchema` with `medical_history_summary` completely excluded. |
| `test_receptionist_cannot_bypass_restrictions_through_any_endpoint` | **PASSED** | Verifies receptionist cannot receive medical summaries via `GET /patients/{id}`, `GET /patients/user/{id}`, or `GET /patients` list; `POST /patients` strips clinical history. |
| `test_doctor_access_follows_verified_authorization_rules` | **PASSED** | Verified doctor role access receives full clinical profile with medical summary per authoritative monolith rules. |
| `test_admin_permissions_remain_intact` | **PASSED** | Administrators retain full institutional supervision access. |
| `test_unauthorized_patient_access_without_role` | **PASSED** | User without an authorized hospital role (e.g. GUEST) is blocked with 403 Forbidden. |
| `test_list_patients_staff_allowed_patient_forbidden` | **PASSED** | Staff (Admin, Doctor, Receptionist) can list patients; patients are blocked with 403 Forbidden. |
| `test_dual_role_receptionist_and_doctor_access` | **PASSED** | Dual-role user (RECEPTIONIST + DOCTOR) receives full clinical profile while pure RECEPTIONIST receives administrative profile. |

### 2.5. Doctor Directory & Management (`test_doctors.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_doctor_search_public` | **PASSED** | Public search directory supporting department filtering and telehealth filtering. |
| `test_doctor_self_profile_and_update` | **PASSED** | Doctor retrieves `/doctors/me` and updates consultation fee, bio, and telehealth availability. |
| `test_admin_doctor_provisioning_and_speciality_assignment` | **PASSED** | Admin provisions doctor and manages many-to-many speciality mappings (`doctor_specialities`). |
| `test_doctor_creation_forbidden_for_non_admin` | **PASSED** | Enforces 403 Forbidden when non-admin attempts doctor profile creation. |

### 2.6. Receptionist & Admin Profiles (`test_receptionists_admins.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_create_and_get_receptionist_profile` | **PASSED** | Admin creates receptionist staff profile; receptionist reads profile via `/receptionists/me`. |
| `test_receptionist_creation_forbidden_for_non_admin` | **PASSED** | Non-administrators blocked from creating receptionist records (403 Forbidden). |
| `test_create_and_get_admin_profile` | **PASSED** | Admin provisions governance profile; administrator reads profile via `/admins/me`. |
| `test_admin_profile_forbidden_for_other_roles` | **PASSED** | Doctors and patients blocked from accessing administrative governance profiles (403 Forbidden). |

### 2.7. Authentication & RBAC Integration (`test_rbac_integration.py`)
| Test Name | Status | Description |
|---|---|---|
| `test_unauthenticated_request_to_protected_endpoint` | **PASSED** | Missing Authorization header rejected with 401 Unauthorized. |
| `test_malformed_token_header` | **PASSED** | Basic auth or malformed bearer token strings rejected with 401 Unauthorized. |
| `test_tampered_token_signature_rejected` | **PASSED** | Tokens signed with invalid secret key or altered payloads rejected with 401 Unauthorized. |
| `test_expired_token_rejected` | **PASSED** | Tokens with expired timestamps (`exp < now`) rejected with 401 Unauthorized. |
| `test_insufficient_role_returns_403` | **PASSED** | Valid authenticated tokens lacking required role return 403 Forbidden. |

---

## 3. Database Ownership Verification

All 7 owned tables were exercised and validated against the relational schema:
1. `departments`: CRUD, hierarchical self-reference `head_of_department_id` with `post_update`, active status filtering.
2. `specialities`: CRUD, foreign key `department_id` with cascade.
3. `patient_profiles`: 1-to-1 logical reference with `user_id`, baseline medical summary, emergency contact fields.
4. `doctor_profiles`: 1-to-1 logical reference with `user_id`, `department_id`, license uniqueness, consultation fee precision.
5. `doctor_specialities`: Many-to-many relationship with composite uniqueness (`doctor_id`, `speciality_id`) and primary flag.
6. `receptionist_profiles`: 1-to-1 logical reference with `user_id`, staff ID uniqueness, desk location.
7. `admin_profiles`: 1-to-1 logical reference with `user_id`, employee ID uniqueness, institutional scope.

---

## 4. Live MySQL Integration Gate Status

- **Status:** **NOT VERIFIED (Docker Daemon Stopped)**
- **Reason:** Docker Desktop is installed, but the background service `docker-desktop` is not active on this Windows host.
- **Protocol Compliance:** Marked strictly as **NOT VERIFIED** per task instructions. Unit and isolated integration tests were executed on the dedicated SQLite test harness without touching the original database.
