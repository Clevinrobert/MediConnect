"""
Add created_by_id to telehealth_sessions
Version: 0002_add_created_by_id
"""

VERSION = "0002_add_created_by_id"


def apply(conn):
    """Executes alignment statements idempotently."""
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema=DATABASE() AND table_name='telehealth_sessions' AND column_name='created_by_id'"
    )
    if cur.fetchone()[0] == 0:
        cur.execute("ALTER TABLE `telehealth_sessions` ADD COLUMN `created_by_id` BIGINT NULL")

