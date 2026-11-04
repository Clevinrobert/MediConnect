# MediConnect Agile Team Collaboration & Git Workflow

This guide details the collaboration protocols, Git branching strategy, code review policies, and Agile workflows for our four-developer engineering team.

---

## 1. Team Module Assignments

| Developer | Primary Responsibility | Focus Directory / App |
|---|---|---|
| **Developer 1 (Auth & Admin)** | User accounts, MFA, RBAC permissions, Hospital Admin backoffice | `backend/django_app/apps/accounts/`, `backend/shared/permissions/` |
| **Developer 2 (Patient Portal)** | Patient onboarding, profile management, appointment booking UI | `frontend/templates/patient/`, `backend/django_app/apps/core/` |
| **Developer 3 (Doctor & Schedules)**| Doctor availability, weekly schedules, consultation slots | `backend/django_app/apps/core/`, `backend/fastapi_app/api/v1/` |
| **Developer 4 (Telehealth & Prescriptions)**| WebRTC telehealth rooms, prescription generation, digital signatures | `storage/prescriptions/`, `backend/fastapi_app/api/v1/` |

---

## 2. Git Branching Strategy

MediConnect follows **Git Flow** tailored for Agile sprint delivery:

```
[ main ] -----------------------------------------------> Production Releases
   ^
   | (Sprint Release PR)
[ develop ] --------------------------------------------> Shared Integration
   ^       ^                ^               ^
   |       |                |               |
[ feature/patient-portal ] [ feature/doctor-management ] ... Feature Branches
```

### Key Branching Conventions
- `main`: Production-ready, highly stable code. Direct commits to `main` are strictly prohibited.
- `develop`: Shared integration branch for sprint tasks. All feature branches originate from and merge back into `develop`.
- `feature/{module-name}`: Isolated branch where individual developers build their assigned stories.

### Standard Branch Naming
- `feature/authentication`
- `feature/patient-portal`
- `feature/doctor-management`
- `feature/appointments`
- `feature/consultations`
- `feature/prescriptions`
- `fix/{issue-description}`

---

## 3. Step-by-Step Developer Workflow

### Step 1: Sync with Latest Develop
```powershell
git checkout develop
git pull origin develop
```

### Step 2: Create a Feature Branch
```powershell
git checkout -b feature/patient-portal
```

### Step 3: Implement Feature & Maintain Tests
- Write module code according to project architecture conventions.
- Place business rules inside `backend/shared/services/`.
- Keep API endpoints and web views thin.
- Add or update tests in `tests/backend/` and `tests/integration/`.

### Step 4: Run Test Suite Locally
Before committing or creating a pull request, verify 100% test pass rate:
```powershell
.\venv\Scripts\pytest -v
```

### Step 5: Commit Clean Atomic Changes
```powershell
git add .
git commit -m "feat(patient): add profile viewing and appointment placeholder"
git push origin feature/patient-portal
```

### Step 6: Open a Pull Request (PR)
- Target: `develop`
- Include a descriptive summary of changes, screenshots (if UI changed), and test results.
- If database models were added or modified, explicitly flag: `[Schema Change Included]`.
- Request reviews from at least one peer developer.

---

## 4. Code Review & Integration Principles

1. **Database Schema Authority**: Every PR containing migration files must be reviewed by the Database Lead to prevent constraint conflicts.
2. **Isolation Guarantee**: Do not modify another developer's app directory without prior cross-team coordination.
3. **No Direct Commits**: Branch protection rules should be enforced on `main` and `develop`.
4. **Documentation**: Update respective README files (`frontend/README.md`, `backend/fastapi_app/README.md`, `database/README.md`) whenever adding new endpoints, templates, or environment variables.

