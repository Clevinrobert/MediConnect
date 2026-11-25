"""
Align Prescription Documents Columns with ORM Model
Version: 0003_align_prescription_documents_columns
Adds document_uuid, file_checksum_sha256, file_size_bytes, and generated_by_id.
"""

VERSION = "0003_align_prescription_documents_columns"


def apply(conn):
    """Executes alignment statements idempotently."""
    cur = conn.cursor()
    columns_to_add = [
        ("document_uuid", "VARCHAR(36) NULL"),
        ("file_checksum_sha256", "VARCHAR(64) NULL"),
        ("file_size_bytes", "BIGINT NOT NULL DEFAULT 0"),
        ("generated_by_id", "BIGINT NULL"),
    ]
    for col, col_def in columns_to_add:
        cur.execute(
            f"SELECT COUNT(*) FROM information_schema.columns "
            f"WHERE table_schema=DATABASE() AND table_name='prescription_documents' AND column_name='{col}'"
        )
        if cur.fetchone()[0] == 0:
            cur.execute(f"ALTER TABLE `prescription_documents` ADD COLUMN `{col}` {col_def}")

    cur.execute("UPDATE `prescription_documents` SET `document_uuid` = UUID() WHERE `document_uuid` IS NULL")
    cur.execute("UPDATE `prescription_documents` SET `file_checksum_sha256` = `sha256_hash` WHERE `file_checksum_sha256` IS NULL AND `sha256_hash` IS NOT NULL")
    cur.execute("UPDATE `prescription_documents` SET `file_size_bytes` = `file_size` WHERE `file_size_bytes` = 0 AND `file_size` IS NOT NULL")
