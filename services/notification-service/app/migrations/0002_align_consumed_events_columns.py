"""
Align Consumed Events Columns with ORM Model
Version: 0002_align_consumed_events_columns
Adds consumer, notification_id, and processed_at columns to consumed_events table.
"""

VERSION = "0002_align_consumed_events_columns"


def apply(conn):
    """Executes alignment statements idempotently."""
    cur = conn.cursor()
    columns_to_add = [
        ("consumer", "VARCHAR(50) NOT NULL DEFAULT 'notification_service'"),
        ("notification_id", "BIGINT NULL"),
        ("processed_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"),
    ]
    for col, col_def in columns_to_add:
        cur.execute(
            f"SELECT COUNT(*) FROM information_schema.columns "
            f"WHERE table_schema=DATABASE() AND table_name='consumed_events' AND column_name='{col}'"
        )
        if cur.fetchone()[0] == 0:
            cur.execute(f"ALTER TABLE `consumed_events` ADD COLUMN `{col}` {col_def}")
