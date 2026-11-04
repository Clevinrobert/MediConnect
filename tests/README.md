# MediConnect Test Suite

Automated test foundation covering FastAPI health & authentication endpoints, Django user and role models, and database schema integration.

---

## Test Organization

```
tests/
├── backend/
│   ├── test_health.py        # FastAPI health, readiness, and OpenAPI schema generation
│   └── test_auth.py          # Token contracts, PBKDF2 hashing, RBAC permissions, and validators
├── integration/
│   └── test_database.py      # Database connectivity, initial roles, FK relationships & rollback
└── README.md
```

---

## Running Tests

From the project root with the virtual environment activated:

```powershell
# Run all automated tests
.\venv\Scripts\pytest -v

# Run backend API tests only
.\venv\Scripts\pytest tests/backend/ -v

# Run database integration tests only
.\venv\Scripts\pytest tests/integration/ -v
```

---

## Data Safety Guarantee

All database integration tests execute inside an isolated Django atomic transaction block (`transaction.atomic()`) with `transaction.set_rollback(True)`, ensuring zero test artifacts are permanently persisted into your development or production database.

