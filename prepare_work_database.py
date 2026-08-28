#!/usr/bin/env python3
"""Полная очистка пользовательских данных перед началом эксплуатации.

Скрипт сохраняет только служебные таблицы, необходимые для запуска приложения,
а перед удалением всегда создаёт согласованную резервную копию SQLite.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core.paths import DB_PATH


REQUIRED_STRUCTURE_TABLES = {
    "app_meta",
    "blocks",
    "wells",
    "settings",
    "schema_migrations",
}

# Эти таблицы описывают саму базу, миграции и возможность входа в приложение.
# Все остальные таблицы считаются пользовательскими и очищаются, включая
# справочники, структуру полигона и настройки отображения.
PRESERVED_SYSTEM_TABLES = {
    "app_meta",
    "schema_migrations",
    "schema_version",
    "settings",
    "users",
}


@dataclass(frozen=True)
class CleanupResult:
    database: Path
    backup: Path
    deleted_rows: dict[str, int]
    preserved_rows: dict[str, int]

    @property
    def total_deleted(self) -> int:
        return sum(self.deleted_rows.values())


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _table_names(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
            """
        )
    }


def _row_count(connection: sqlite3.Connection, table: str) -> int:
    return int(
        connection.execute(
            f"SELECT COUNT(*) FROM {_quote_identifier(table)}"
        ).fetchone()[0]
    )


def inspect_database(database: str | Path) -> tuple[dict[str, int], dict[str, int]]:
    """Вернуть объёмы удаляемых и системных данных без изменения базы."""
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"База данных не найдена: {path}")

    with sqlite3.connect(path) as connection:
        tables = _table_names(connection)
        missing = REQUIRED_STRUCTURE_TABLES - tables
        if missing:
            names = ", ".join(sorted(missing))
            raise RuntimeError(
                f"Файл не похож на рабочую базу «Учёт Полигона». "
                f"Отсутствуют таблицы: {names}"
            )
        cleaned = {
            table: _row_count(connection, table)
            for table in sorted(tables - PRESERVED_SYSTEM_TABLES)
        }
        preserved = {
            table: _row_count(connection, table)
            for table in sorted(PRESERVED_SYSTEM_TABLES)
            if table in tables
        }
    return cleaned, preserved


def _backup_database(
    source: sqlite3.Connection,
    database: Path,
    backup_dir: Path,
) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / f"{database.stem}_before_cleanup_{stamp}.db"
    with sqlite3.connect(backup_path) as backup:
        source.backup(backup)
        result = backup.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise RuntimeError("Не удалось проверить резервную копию базы.")
    return backup_path


def clean_database(
    database: str | Path,
    backup_dir: str | Path | None = None,
) -> CleanupResult:
    """Создать резервную копию и удалить все пользовательские данные."""
    path = Path(database).resolve()
    cleaned_before, preserved_before = inspect_database(path)
    target_backup_dir = (
        Path(backup_dir).resolve()
        if backup_dir is not None
        else path.parent / "backups"
    )

    connection = sqlite3.connect(path, timeout=10)
    backup_path: Path | None = None
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError("Исходная база не прошла проверку целостности.")

        backup_path = _backup_database(
            connection,
            database=path,
            backup_dir=target_backup_dir,
        )

        existing = _table_names(connection)
        tables_to_clean = sorted(existing - PRESERVED_SYSTEM_TABLES)
        # Родительские и дочерние справочники удаляются вместе. Проверка
        # внешних ключей выполняется перед фиксацией транзакции.
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")
        for table in tables_to_clean:
            connection.execute(f"DELETE FROM {_quote_identifier(table)}")

        if "sqlite_sequence" in {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }:
            if tables_to_clean:
                placeholders = ", ".join("?" for _ in tables_to_clean)
                connection.execute(
                    f"DELETE FROM sqlite_sequence WHERE name IN ({placeholders})",
                    tables_to_clean,
                )

        violations = list(connection.execute("PRAGMA foreign_key_check"))
        if violations:
            raise RuntimeError(
                f"После очистки обнаружены нарушения внешних ключей: "
                f"{len(violations)}"
            )
        connection.commit()
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("VACUUM")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    cleaned_after, preserved_after = inspect_database(path)
    not_empty = {
        table: count for table, count in cleaned_after.items() if count != 0
    }
    if not_empty:
        raise RuntimeError(f"Не все пользовательские таблицы очищены: {not_empty}")
    if preserved_after != preserved_before:
        raise RuntimeError(
            "Количество записей в сохраняемых справочниках изменилось. "
            f"До: {preserved_before}; после: {preserved_after}"
        )
    if backup_path is None:
        raise RuntimeError("Резервная копия не была создана.")

    return CleanupResult(
        database=path,
        backup=backup_path,
        deleted_rows=cleaned_before,
        preserved_rows=preserved_after,
    )


def _print_preview(
    database: Path,
    cleaned: dict[str, int],
    preserved: dict[str, int],
) -> None:
    print(f"База: {database}")
    print()
    print("Будут полностью очищены пользовательские данные и справочники:")
    for table, count in cleaned.items():
        if count:
            print(f"  {table}: {count}")
    print(f"Всего записей к удалению: {sum(cleaned.values())}")
    print()
    print("Будут сохранены только системные таблицы:")
    for table, count in preserved.items():
        print(f"  {table}: {count}")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Полностью очистить пользовательские данные и справочники базы "
            "«Учёт Полигона» перед началом эксплуатации."
        )
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DB_PATH,
        help=f"Путь к базе SQLite (по умолчанию: {DB_PATH})",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="Каталог резервной копии (по умолчанию: data/backups)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Не запрашивать интерактивное подтверждение.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    database = args.database.resolve()
    try:
        cleaned, preserved = inspect_database(database)
        _print_preview(database, cleaned, preserved)

        if not args.yes:
            print()
            answer = input(
                "Закройте приложение и введите ОЧИСТИТЬ для продолжения: "
            ).strip()
            if answer != "ОЧИСТИТЬ":
                print("Очистка отменена. База не изменена.")
                return 1

        result = clean_database(database, backup_dir=args.backup_dir)
    except (OSError, sqlite3.Error, RuntimeError) as error:
        print(f"ОШИБКА: {error}", file=sys.stderr)
        return 2

    print()
    print(f"Готово. Удалено записей: {result.total_deleted}")
    print(f"Резервная копия: {result.backup}")
    print("База готова к заполнению справочников заново.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
