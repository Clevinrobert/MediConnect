# MediConnect Database Architecture & Conventions

MediConnect uses **MySQL 8 (InnoDB engine)** as its unified, relational database.

---

## 1. Authoritative Schema Ownership

> **CRITICAL RULE**:  
> **Django ORM and Django migrations are the sole authoritative schema-management mechanism.**  
> - FastAPI, test runners, and developer tools access this exact schema directly.  
> - No competing migration tools (such as Alembic, Flyway, or Liquibase) are permitted.  
> - All DDL changes must be authored as Django models and applied via `python manage.py makemigrations` and `python manage.py migrate`.

---

## 2. Initial Database Provisioning

To create the database on MySQL 8 via MySQL CLI or MySQL Workbench:

```sql
CREATE DATABASE IF NOT EXISTS mediconnect
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;
```

---

## 3. Foundation Tables Specification

### Table: `users`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Unique user ID |
| `username` | VARCHAR(150) | UNIQUE, NOT NULL, INDEX | Login username |
| `email` | VARCHAR(254) | UNIQUE, NOT NULL, INDEX | Primary email address |
| `password_hash` | VARCHAR(255) | NOT NULL | PBKDF2-SHA256 hashed password |
| `phone` | VARCHAR(20) | NULL | Optional contact phone |
| `is_active` | BOOLEAN | DEFAULT TRUE, NOT NULL | Account active status |
| `is_verified` | BOOLEAN | DEFAULT FALSE, NOT NULL | Account verification flag |
| `is_staff` | BOOLEAN | DEFAULT FALSE, NOT NULL | Administrative staff access flag |
| `is_superuser` | BOOLEAN | DEFAULT FALSE, NOT NULL | Superuser flag |
| `created_at` | DATETIME(6) | NOT NULL | Timestamp of account creation |
| `updated_at` | DATETIME(6) | NOT NULL | Timestamp of last profile update |

### Table: `roles`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Unique role ID |
| `role_name` | VARCHAR(50) | UNIQUE, NOT NULL, INDEX | Canonical uppercase role name |
| `description` | TEXT | NULL | Description of role responsibilities |

#### Initial Role Set:
- `PATIENT`: Hospital patient seeking appointments and telehealth sessions
- `DOCTOR`: Medical practitioner conducting consultations and clinical reviews
- `ADMIN`: Hospital system administrator with global management authority
- `RECEPTIONIST`: Front-desk staff managing patient check-ins and appointments

### Table: `user_roles`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | BIGINT | PRIMARY KEY, AUTO_INCREMENT | Assignment ID |
| `user_id` | BIGINT | FOREIGN KEY -> `users.id` (ON DELETE CASCADE) | Assigned user |
| `role_id` | BIGINT | FOREIGN KEY -> `roles.id` (ON DELETE CASCADE) | Assigned role |
| `assigned_by` | BIGINT | FOREIGN KEY -> `users.id` (ON DELETE SET NULL), NULL | Auditor who assigned role |
| `assigned_at` | DATETIME(6) | NOT NULL | Timestamp of assignment |

**Unique Constraint**: `UNIQUE (user_id, role_id)`

---

## 4. Applying Migrations

With the virtual environment activated and `.env` configured:

```powershell
# Create new migrations after modifying Django models
python backend\django_app\manage.py makemigrations

# Apply migrations to MySQL database
python backend\django_app\manage.py migrate
```

---

## 5. Seeding Initial Roles

To seed initial roles (`PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`) into the database:

```powershell
python -c "
import os, sys
sys.path.insert(0, 'backend/django_app')
sys.path.insert(0, 'backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django; django.setup()
from apps.accounts.models import Role
from shared.database.base import INITIAL_ROLES

for r in INITIAL_ROLES:
    obj, created = Role.objects.get_or_create(role_name=r['name'], defaults={'description': r['description']})
    print(f'Role {r[\"name\"]}: {\"Created\" if created else \"Already exists\"}')
"
```

