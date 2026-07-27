from __future__ import annotations

import sqlite3

from prepare_work_database import clean_database, inspect_database


def _make_database(path) -> None:
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE app_meta(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE schema_migrations(filename TEXT PRIMARY KEY);
            CREATE TABLE blocks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_no TEXT NOT NULL
            );
            CREATE TABLE wells(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_id INTEGER NOT NULL REFERENCES blocks(id),
                well_no TEXT NOT NULL
            );
            CREATE TABLE daily_readings(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                well_id INTEGER NOT NULL REFERENCES wells(id),
                date TEXT NOT NULL
            );
            CREATE TABLE acid_levels(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL
            );
            CREATE TABLE well_regulation_history(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                well_id INTEGER NOT NULL REFERENCES wells(id)
            );

            INSERT INTO app_meta VALUES ('schema_version', '43');
            INSERT INTO settings VALUES ('theme', 'dark');
            INSERT INTO schema_migrations VALUES ('043_pump_capacity_limits.sql');
            INSERT INTO blocks(block_no) VALUES ('1-1');
            INSERT INTO wells(block_id, well_no) VALUES (1, '01');
            INSERT INTO daily_readings(well_id, date) VALUES (1, '2026-07-01');
            INSERT INTO acid_levels(date) VALUES ('2026-07-01');
            INSERT INTO well_regulation_history(well_id) VALUES (1);
            """
        )


def test_clean_database_removes_business_data_and_preserves_system(tmp_path):
    database = tmp_path / "uchet.db"
    backups = tmp_path / "backups"
    _make_database(database)

    before, preserved_before = inspect_database(database)
    result = clean_database(database, backup_dir=backups)

    after, preserved_after = inspect_database(database)
    assert before["daily_readings"] == 1
    assert before["acid_levels"] == 1
    assert before["well_regulation_history"] == 1
    assert before["blocks"] == 1
    assert before["wells"] == 1
    assert all(count == 0 for count in after.values())
    assert preserved_after == preserved_before
    assert result.total_deleted == 5
    assert result.backup.is_file()

    with sqlite3.connect(result.backup) as backup:
        assert backup.execute("SELECT COUNT(*) FROM daily_readings").fetchone()[0] == 1
        assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    with sqlite3.connect(database) as cleaned:
        assert cleaned.execute("SELECT COUNT(*) FROM blocks").fetchone()[0] == 0
        assert cleaned.execute("SELECT COUNT(*) FROM wells").fetchone()[0] == 0
        assert cleaned.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 1
        assert cleaned.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
