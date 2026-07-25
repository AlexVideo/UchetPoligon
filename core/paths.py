"""Пути приложения при запуске из исходников и из сборки PyInstaller."""

from __future__ import annotations

import sys
from pathlib import Path


FROZEN = bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))

if FROZEN:
    RESOURCE_ROOT = Path(sys._MEIPASS).resolve()
    APP_ROOT = Path(sys.executable).resolve().parent
else:
    RESOURCE_ROOT = Path(__file__).resolve().parents[1]
    APP_ROOT = RESOURCE_ROOT

SQL_DIR = RESOURCE_ROOT / "app" / "sql"
ASSETS_DIR = RESOURCE_ROOT / "assets"
DATA_DIR = APP_ROOT / "data"
DB_PATH = DATA_DIR / "uchet.db"


def resource_path(relative_path: str | Path) -> Path:
    """Вернуть путь к ресурсу, включённому в сборку."""
    return RESOURCE_ROOT / Path(relative_path)
