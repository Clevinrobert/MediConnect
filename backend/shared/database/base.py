"""
MediConnect Database Constants & Schema Definitions
Authoritative definitions for the MySQL database layer.
"""

DATABASE_NAME = "mediconnect"

TABLE_USERS = "users"
TABLE_ROLES = "roles"
TABLE_USER_ROLES = "user_roles"

INITIAL_ROLES = [
    {"name": "PATIENT", "description": "Hospital patient seeking appointments and telehealth consultations"},
    {"name": "DOCTOR", "description": "Medical professional conducting appointments and telehealth sessions"},
    {"name": "ADMIN", "description": "Hospital system administrator with global operational authority"},
    {"name": "RECEPTIONIST", "description": "Front-desk personnel handling patient check-in and basic scheduling"}
]

CREATE_DATABASE_SQL = """
CREATE DATABASE IF NOT EXISTS mediconnect
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;
""".strip()

