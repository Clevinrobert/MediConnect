"""
Utility script to wait for MySQL database availability before running migrations.
Used by container entrypoints to ensure database readiness.
"""
import os
import sys
import time
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
env_file = PROJECT_ROOT / ".env"
if env_file.exists():
    load_dotenv(env_file)
else:
    load_dotenv()

import pymysql


def wait_for_db(max_retries: int = 30, delay_seconds: float = 2.0) -> bool:
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = int(os.getenv("DB_PORT", "3306"))
    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "")
    database = os.getenv("DB_NAME", "mediconnect")

    print(f"Waiting for database connection at {host}:{port}/{database}...")
    for attempt in range(1, max_retries + 1):
        try:
            conn = pymysql.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database=database,
                connect_timeout=3,
            )
            conn.close()
            print("Database connection successfully established!")
            return True
        except Exception as exc:
            print(f"[{attempt}/{max_retries}] Database not ready yet ({exc}). Retrying in {delay_seconds}s...")
            time.sleep(delay_seconds)

    print(f"CRITICAL: Timed out waiting for database at {host}:{port}/{database} after {max_retries} attempts.")
    return False


if __name__ == "__main__":
    retries = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    delay = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    if not wait_for_db(max_retries=retries, delay_seconds=delay):
        sys.exit(1)
