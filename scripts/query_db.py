#!/usr/bin/env python
"""
MediConnect Database Query Tool
Executes raw SQL queries against the active MediConnect database and pretty-prints results.
"""

import os
import sys
from pathlib import Path

# Setup paths
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent

sys.path.insert(0, str(project_root / "backend" / "django_app"))
sys.path.insert(0, str(project_root / "backend"))
sys.path.insert(0, str(project_root))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()

from django.db import connection


def format_table(columns, rows):
    if not rows:
        print(f"\n[Empty result: 0 rows returned]\nColumns: {', '.join(columns)}\n")
        return

    col_widths = [len(str(c)) for c in columns]
    for r in rows:
        for i, val in enumerate(r):
            val_str = str(val) if val is not None else "NULL"
            col_widths[i] = max(col_widths[i], len(val_str))

    header = " | ".join(str(columns[i]).ljust(col_widths[i]) for i in range(len(columns)))
    sep = "-+-".join("-" * col_widths[i] for i in range(len(columns)))

    print("\n" + header)
    print(sep)
    for r in rows:
        line = " | ".join((str(r[i]) if r[i] is not None else "NULL").ljust(col_widths[i]) for i in range(len(columns)))
        print(line)
    print(f"\n({len(rows)} row(s) returned)\n")


def execute_sql(sql):
    sql = sql.strip()
    if not sql:
        return
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql)
            if cursor.description:
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()
                format_table(columns, rows)
            else:
                print(f"\n[OK] Query executed successfully. ({cursor.rowcount} row(s) affected)\n")
    except Exception as exc:
        print(f"\n[SQL ERROR]: {exc}\n")


def main():
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        execute_sql(query)
    else:
        print("=" * 65)
        print("  MediConnect Interactive SQL Console")
        print("  Type any SQL query (e.g. SELECT * FROM users;)")
        print("  Type 'tables' to list tables. Type 'exit' or 'quit' to close.")
        print("=" * 65)
        while True:
            try:
                line = input("SQL> ").strip()
                if line.lower() in ("exit", "quit", "q"):
                    break
                elif line.lower() in ("tables", "show tables;"):
                    execute_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;" if "sqlite" in connection.settings_dict["ENGINE"] else "SHOW TABLES;")
                elif line:
                    execute_sql(line)
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break


if __name__ == "__main__":
    main()

