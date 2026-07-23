from __future__ import annotations

import glob
import os
import re
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "app" / "sql"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "uchet.db"

_ALTER_ADD_COLUMN = re.compile(
    r"(?im)^\s*ALTER\s+TABLE\s+([\w\"]+)\s+ADD\s+COLUMN\s+([\w\"]+)\s+([^;]+);"
)


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    table = table.strip('"')
    column = column.strip('"')
    rows = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    return any(row[1] == column for row in rows)


def _remove_existing_column_additions(conn: sqlite3.Connection, sql: str) -> str:
    """SQLite lacks portable ``ADD COLUMN IF NOT EXISTS``.

    Older project migrations contain repeated ALTER statements.  Skip only an
    ALTER whose target column is already present, leaving the rest of the SQL
    script (views, tables, indexes and metadata) intact.
    """

    def replace(match: re.Match[str]) -> str:
        table, column = match.group(1), match.group(2)
        if _column_exists(conn, table, column):
            return f"-- skipped existing column {table}.{column}"
        return match.group(0)

    return _ALTER_ADD_COLUMN.sub(replace, sql)


def run_sql(conn: sqlite3.Connection, sql_path: str | Path) -> None:
    path = Path(sql_path)
    sql = path.read_text(encoding="utf-8")
    sql = _remove_existing_column_additions(conn, sql)
    print(f"[migrate] applying {path.name}")
    conn.executescript(sql)


def _ensure_migration_log(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            filename TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )


def _baseline_existing_database(conn: sqlite3.Connection, files: list[str]) -> None:
    """Record legacy migrations for a database created by the old runner."""
    applied = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
    if applied:
        return
    has_blocks = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='blocks'"
    ).fetchone()
    if not has_blocks:
        return
    try:
        version_row = conn.execute(
            "SELECT value FROM app_meta WHERE key='schema_version'"
        ).fetchone()
    except sqlite3.OperationalError:
        return
    if not version_row:
        return

    value = str(version_row[0])
    match = re.match(r"(\d+)", value)
    if not match:
        return
    current_number = int(match.group(1))
    for filename in files:
        file_match = re.match(r"(\d+)", Path(filename).name)
        if file_match and int(file_match.group(1)) <= current_number:
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(filename) VALUES (?)",
                (Path(filename).name,),
            )


def run_all(db_path: str | os.PathLike[str] | None = None) -> None:
    """Apply every not-yet-recorded migration to ``db_path``."""
    target = Path(db_path) if db_path is not None else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_dirs()
    files = sorted(glob.glob(str(SQL_DIR / "*.sql")))

    conn = sqlite3.connect(target)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        _ensure_migration_log(conn)
        _baseline_existing_database(conn, files)
        applied = {
            row[0] for row in conn.execute("SELECT filename FROM schema_migrations")
        }
        for path in files:
            filename = Path(path).name
            if filename in applied:
                continue
            run_sql(conn, path)
            conn.execute(
                "INSERT INTO schema_migrations(filename) VALUES (?)", (filename,)
            )
        conn.commit()
        try:
            row = conn.execute(
                "SELECT value FROM app_meta WHERE key='schema_version'"
            ).fetchone()
            version = row[0] if row else "unknown"
        except sqlite3.OperationalError:
            version = "unknown"
        print(f"[migrate] schema_version = {version}")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"[migrate] done. DB at {target}")


def main() -> None:
    run_all()


if __name__ == "__main__":
    main()
