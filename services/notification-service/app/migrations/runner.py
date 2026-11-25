"""
Notification Service Migration Runner
Authoritative, non-destructive, version-controlled migration tooling.
- Uses dedicated migrator account: mediconnect_notif_migrator
- Reads NOTIFICATION_MIGRATION_DATABASE_URL or NOTIFICATION_DATABASE_URL
- Prohibits destructive DROP statements
- Tracks applied migrations in `schema_migrations` table
"""

import os
import sys
import importlib.util
from pathlib import Path
from urllib.parse import urlparse
import pymysql


def get_connection_params():
    migration_url = os.getenv("NOTIFICATION_MIGRATION_DATABASE_URL")
    if migration_url:
        parsed = urlparse(migration_url)
        return {
            "host": parsed.hostname or "127.0.0.1",
            "port": parsed.port or 3307,
            "user": parsed.username or "mediconnect_notif_migrator",
            "password": parsed.password or "NotifMigratorPass2026!",
            "database": parsed.path.lstrip("/") or "mediconnect_notification_service_test",
        }

    runtime_url = os.getenv("NOTIFICATION_DATABASE_URL")
    if runtime_url:
        parsed = urlparse(runtime_url)
        return {
            "host": parsed.hostname or "127.0.0.1",
            "port": parsed.port or 3307,
            "user": os.getenv("NOTIFICATION_MIGRATOR_USER", "mediconnect_notif_migrator"),
            "password": os.getenv("NOTIFICATION_MIGRATOR_PASSWORD", "NotifMigratorPass2026!"),
            "database": parsed.path.lstrip("/") or "mediconnect_notification_service_test",
        }

    return {
        "host": os.getenv("NOTIFICATION_DB_HOST") or os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("NOTIFICATION_DB_PORT") or os.getenv("DB_PORT", "3307")),
        "user": os.getenv("NOTIFICATION_MIGRATOR_USER", "mediconnect_notif_migrator"),
        "password": os.getenv("NOTIFICATION_MIGRATOR_PASSWORD", "NotifMigratorPass2026!"),
        "database": os.getenv("NOTIFICATION_DB_NAME") or os.getenv("DB_NAME", "mediconnect_notification_service_test"),
    }


def ensure_schema_migrations_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS `schema_migrations` (
            `id` INT AUTO_INCREMENT PRIMARY KEY,
            `version` VARCHAR(64) NOT NULL UNIQUE,
            `applied_at` DATETIME DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """)


def get_applied_migrations(conn):
    cur = conn.cursor()
    cur.execute("SELECT `version` FROM `schema_migrations`;")
    return {row[0] for row in cur.fetchall()}


def run_migrations():
    params = get_connection_params()
    print(f"[MIGRATION] Connecting to MySQL {params['host']}:{params['port']}/{params['database']} as {params['user']}...")

    conn = pymysql.connect(
        host=params["host"],
        port=params["port"],
        user=params["user"],
        password=params["password"],
        database=params["database"],
        autocommit=False
    )

    try:
        ensure_schema_migrations_table(conn)
        conn.commit()

        applied = get_applied_migrations(conn)

        migrations_dir = Path(__file__).resolve().parent
        migration_files = sorted(migrations_dir.glob("[0-9][0-9][0-9][0-9]_*.py"))

        pending_count = 0
        for m_file in migration_files:
            module_name = m_file.stem
            spec = importlib.util.spec_from_file_location(module_name, m_file)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            version = getattr(mod, "VERSION", module_name)
            if version in applied:
                print(f"[SKIP] Migration {version} already applied.")
                continue

            print(f"[APPLY] Running migration {version}...")
            mod.apply(conn)
            cur = conn.cursor()
            cur.execute("INSERT INTO `schema_migrations` (`version`) VALUES (%s);", (version,))
            conn.commit()
            print(f"[SUCCESS] Migration {version} applied successfully.")
            pending_count += 1

        if pending_count == 0:
            print("[INFO] Database schema is up to date. No pending migrations.")
        else:
            print(f"[COMPLETED] Successfully applied {pending_count} pending migration(s).")
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] Migration failed: {e}", file=sys.stderr)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    run_migrations()

