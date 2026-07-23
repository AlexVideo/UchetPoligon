from __future__ import annotations
import pytest
import os


@pytest.fixture(scope="session", autouse=True)
def _temp_db_and_schema(tmp_path_factory):
    """Создаёт временную БД для тестов и накатывает миграции."""
    from core.db.dao import Database
    
    # Создаём временную папку для БД
    tmpdir = tmp_path_factory.mktemp("dbsession")
    db_path = str(tmpdir / "uchet_test.db")
    
    # Накатываем миграции
    _run_migrations(db_path)
    
    # Подменяем DEFAULT_DB в DAO напрямую
    import core.db.dao
    core.db.dao.DEFAULT_DB = db_path
    
    yield db_path


def _run_migrations(db_path: str):
    """Использует тот же повторяемый мигратор, что и приложение."""
    from core.db.migrate import run_all

    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    run_all(db_path)
    print(f"[conftest] test DB created at {db_path}")
