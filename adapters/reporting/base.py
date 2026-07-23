from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from pathlib import Path
from core.db.dao import Database

class ReportGenerator(ABC):
    """Базовый класс для генераторов отчётов."""
    
    def __init__(self, db: Database):
        self.db = db
    
    @abstractmethod
    def generate(self, **kwargs) -> bytes:
        """Генерирует отчёт и возвращает его как bytes."""
        pass
    
    @abstractmethod
    def save_to_file(self, filepath: str | Path, **kwargs) -> bool:
        """Сохраняет отчёт в файл."""
        pass
    
    def _ensure_directory(self, filepath: str | Path) -> None:
        """Создаёт директорию для файла, если её нет."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
    
    def _validate_date_format(self, date: str) -> bool:
        """Проверяет формат даты YYYY-MM-DD."""
        import re
        return bool(re.match(r'^\d{4}-\d{2}-\d{2}$', date))
    
    def _get_report_metadata(self) -> Dict[str, Any]:
        """Возвращает метаданные отчёта."""
        from datetime import datetime
        return {
            "generated_at": datetime.now().isoformat(),
            "generator": self.__class__.__name__,
            "version": "1.0"
        } 