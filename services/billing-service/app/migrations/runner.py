"""
Billing Service Migration Runner
Authoritative, non-destructive, version-controlled migration tooling.
- Uses dedicated migrator account: billing_user (or root for test migrations)
- Reads BILLING_MIGRATION_DATABASE_URL or DATABASE_URL
- Tracks applied migrations in `schema_migrations` table
"""

import os
import sys
import importlib.util
from pathlib import Path
from urllib.parse import urlparse
import pymysql


def get_connection_params():
    migration_url = os.getenv("BILLING_MIGRATION_DATABASE_URL") or os.getenv("DATABASE_URL")
    if migration_url:
        parsed = urlparse(migration_url)
        return {
            "host": parsed.hostname or "127.0.0.1",
            "port": parsed.port or 3307,
            "user": parsed.username or "billing_user",
            "password": parsed.password or "billing_pass",
            "database": parsed.path.lstrip("/") or "mediconnect_billing_test",
        }
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3307")),
        "user": os.getenv("DB_USER", "billing_user"),
        "password": os.getenv("DB_PASSWORD", "billing_pass"),
        "database": os.getenv("DB_NAME", "mediconnect_billing_test"),
    }


def ensure_schema_migrations_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `schema_migrations` (
            `id` INT AUTO_INCREMENT PRIMARY KEY,
            `version` VARCHAR(64) NOT NULL UNIQUE,
            `applied_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """)
    conn.commit()


def get_applied_migrations(conn):
    cur = conn.cursor()
    cur.execute("SELECT version FROM schema_migrations ORDER BY id ASC")
    return set(row[0] for row in cur.fetchall())


def run_migrations(conn_params=None):
    params = conn_params or get_connection_params()
    print(f"Connecting to MySQL for Billing migration on {params['host']}:{params['port']}, DB: {params['database']}...")
    conn = pymysql.connect(
        host=params["host"],
        port=params["port"],
        user=params["user"],
        password=params["password"],
        database=params["database"],
        autocommit=False,
    )
    try:
        ensure_schema_migrations_table(conn)
        applied = get_applied_migrations(conn)

        migrations_dir = Path(__file__).parent
        migration_files = sorted(migrations_dir.glob("0*.py"))

        for mfile in migration_files:
            mod_name = mfile.stem
            spec = importlib.util.spec_from_file_location(mod_name, str(mfile))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            version = getattr(mod, "VERSION", mod_name)
            if version in applied:
                print(f"  [SKIPPED] {version} (already applied)")
                continue

            print(f"  [APPLYING] {version}...")
            mod.apply(conn)
            cur = conn.cursor()
            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            conn.commit()
            print(f"  [APPLIED]  {version}")

        print("Billing migrations up to date!")
    finally:
        conn.close()


if __name__ == "__main__":
    run_migrations()

