from __future__ import annotations
import pytest
from pathlib import Path
from core.db.dao import Database
from adapters.reporting import DailyReportGenerator, SummaryReportGenerator

class TestDailyReportGenerator:
    @pytest.fixture
    def db(self): return Database()
    
    @pytest.fixture
    def generator(self, db): return DailyReportGenerator(db)
    
    def test_validate_date_format(self, generator):
        """Тест валидации формата даты."""
        assert generator._validate_date_format("2025-07-15") == True
        assert generator._validate_date_format("2025-7-15") == False
        assert generator._validate_date_format("invalid") == False
    
    def test_generate_daily_report(self, generator, db):
        """Тест генерации ежедневного отчёта."""
        # Создаём тестовые данные
        b1 = db.create_block("B_TEST_REPORT", area_m2=1000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        w2 = db.create_well(b1, "VR-1", "VR")
        
        db.insert_daily_reading({
            "date": "2025-07-15", "block_id": b1, "well_id": w1,
            "pr_counter_prev_eff": 100.0, "pr_counter_curr": 150.0,
            "pr_hours": 10.0, "pr_downtime_h": 2.0,
            "vr_volume_m3": 50.0, "vr_hours": 8.0, "vr_downtime_h": 1.0
        })
        
        db.insert_daily_reading({
            "date": "2025-07-15", "block_id": b1, "well_id": w2,
            "pr_counter_prev_eff": 0.0, "pr_counter_curr": 0.0,
            "pr_hours": 0.0, "pr_downtime_h": 0.0,
            "vr_volume_m3": 100.0, "vr_hours": 12.0, "vr_downtime_h": 0.0
        })
        
        # Генерируем отчёт
        try:
            report_bytes = generator.generate(date="2025-07-15")
            assert len(report_bytes) > 0
            assert report_bytes.startswith(b'PK')  # Excel файл начинается с PK
        except ImportError:
            pytest.skip("openpyxl не установлен")
    
    def test_save_daily_report_to_file(self, generator, db, tmp_path):
        """Тест сохранения ежедневного отчёта в файл."""
        # Создаём тестовые данные
        b1 = db.create_block("B_TEST_SAVE", area_m2=1000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        
        db.insert_daily_reading({
            "date": "2025-07-15", "block_id": b1, "well_id": w1,
            "pr_counter_prev_eff": 100.0, "pr_counter_curr": 150.0,
            "pr_hours": 10.0, "pr_downtime_h": 2.0,
            "vr_volume_m3": 50.0, "vr_hours": 8.0, "vr_downtime_h": 1.0
        })
        
        # Сохраняем отчёт
        filepath = tmp_path / "test_daily_report.xlsx"
        try:
            success = generator.save_to_file(filepath, date="2025-07-15")
            assert success == True
            assert filepath.exists()
            assert filepath.stat().st_size > 0
        except ImportError:
            pytest.skip("openpyxl не установлен")
    
    def test_invalid_date_format(self, generator):
        """Тест обработки неверного формата даты."""
        with pytest.raises(ValueError, match="Неверный формат даты"):
            generator.generate(date="invalid-date")

class TestSummaryReportGenerator:
    @pytest.fixture
    def db(self): return Database()
    
    @pytest.fixture
    def generator(self, db): return SummaryReportGenerator(db)
    
    def test_generate_summary_report(self, generator, db):
        """Тест генерации сводного отчёта."""
        # Создаём тестовые данные за несколько дней
        b1 = db.create_block("B_TEST_SUMMARY", area_m2=1000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        
        for i, date in enumerate(["2025-07-15", "2025-07-16", "2025-07-17"]):
            db.insert_daily_reading({
                "date": date, "block_id": b1, "well_id": w1,
                "pr_counter_prev_eff": 100.0 + i * 50, 
                "pr_counter_curr": 150.0 + i * 50,
                "pr_hours": 10.0, "pr_downtime_h": 2.0,
                "vr_volume_m3": 50.0, "vr_hours": 8.0, "vr_downtime_h": 1.0
            })
        
        # Генерируем сводный отчёт
        try:
            report_bytes = generator.generate(
                start_date="2025-07-15", 
                end_date="2025-07-17"
            )
            assert len(report_bytes) > 0
            assert report_bytes.startswith(b'PK')  # Excel файл
        except ImportError:
            pytest.skip("openpyxl не установлен")
    
    def test_save_summary_report_to_file(self, generator, db, tmp_path):
        """Тест сохранения сводного отчёта в файл."""
        # Создаём тестовые данные
        b1 = db.create_block("B_TEST_SUMMARY_SAVE", area_m2=1000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        
        db.insert_daily_reading({
            "date": "2025-07-15", "block_id": b1, "well_id": w1,
            "pr_counter_prev_eff": 100.0, "pr_counter_curr": 150.0,
            "pr_hours": 10.0, "pr_downtime_h": 2.0,
            "vr_volume_m3": 50.0, "vr_hours": 8.0, "vr_downtime_h": 1.0
        })
        
        # Сохраняем сводный отчёт
        filepath = tmp_path / "test_summary_report.xlsx"
        try:
            success = generator.save_to_file(
                filepath, 
                start_date="2025-07-15", 
                end_date="2025-07-15"
            )
            assert success == True
            assert filepath.exists()
            assert filepath.stat().st_size > 0
        except ImportError:
            pytest.skip("openpyxl не установлен")
    
    def test_invalid_date_range(self, generator):
        """Тест обработки неверного диапазона дат."""
        with pytest.raises(ValueError, match="Неверный формат начальной даты"):
            generator.generate(start_date="invalid", end_date="2025-07-15")
        
        with pytest.raises(ValueError, match="Неверный формат конечной даты"):
            generator.generate(start_date="2025-07-15", end_date="invalid")
    
    def test_empty_date_range(self, generator, db):
        """Тест генерации отчёта для пустого диапазона дат."""
        try:
            report_bytes = generator.generate(
                start_date="2025-01-01", 
                end_date="2025-01-01"
            )
            assert len(report_bytes) > 0
        except ImportError:
            pytest.skip("openpyxl не установлен")

class TestReportGeneratorBase:
    @pytest.fixture
    def db(self): return Database()
    
    @pytest.fixture
    def generator(self, db): 
        # Создаём экземпляр базового класса для тестирования
        from adapters.reporting.base import ReportGenerator
        class TestGenerator(ReportGenerator):
            def generate(self, **kwargs): return b"test"
            def save_to_file(self, filepath, **kwargs): return True
        
        return TestGenerator(db)
    
    def test_ensure_directory(self, generator, tmp_path):
        """Тест создания директории для файла."""
        filepath = tmp_path / "subdir" / "test.xlsx"
        generator._ensure_directory(filepath)
        assert filepath.parent.exists()
    
    def test_get_report_metadata(self, generator):
        """Тест получения метаданных отчёта."""
        metadata = generator._get_report_metadata()
        assert "generated_at" in metadata
        assert "generator" in metadata
        assert "version" in metadata
        assert metadata["generator"] == "TestGenerator" 