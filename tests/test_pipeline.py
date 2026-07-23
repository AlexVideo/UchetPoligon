from __future__ import annotations
import pytest
from core.db.dao import Database
from core.services import PipelineService
from core.models.pipeline import VRPipeline, AcidPipeline, WellPipelineConnection

class TestPipelineService:
    @pytest.fixture
    def db(self): return Database()
    
    @pytest.fixture
    def service(self, db): return PipelineService(db)
    
    def test_create_vr_pipeline(self, service, db):
        """Тест создания трубопровода ВР."""
        b1 = db.create_block("B_TEST_PIPELINE", area_m2=1000.0)
        
        pipeline_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        assert pipeline_id > 0
        
        # Проверяем, что создался
        with db.connect() as con:
            row = con.execute("SELECT * FROM vr_pipelines WHERE id = ?", (pipeline_id,)).fetchone()
            assert row is not None
            assert row["name"] == "ВР-1"
            assert row["pipeline_no"] == 1
    
    def test_create_acid_pipeline(self, service, db):
        """Тест создания кислотного трубопровода."""
        b1 = db.create_block("B_TEST_ACID_PIPE", area_m2=1000.0)
        vr_pipe_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        
        acid_pipe_id = service.create_acid_pipeline(b1, 1, vr_pipe_id, "К-1")
        assert acid_pipe_id > 0
        
        # Проверяем, что создался
        with db.connect() as con:
            row = con.execute("SELECT * FROM acid_pipelines WHERE id = ?", (acid_pipe_id,)).fetchone()
            assert row is not None
            assert row["name"] == "К-1"
            assert row["vr_pipeline_id"] == vr_pipe_id
    
    def test_connect_well_to_pipeline(self, service, db):
        """Тест подключения скважины к трубопроводу."""
        b1 = db.create_block("B_TEST_CONNECT", area_m2=1000.0)
        w1 = db.create_well(b1, "VR-1", "VR")
        vr_pipe_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        
        connection_id = service.connect_well_to_pipeline(
            w1, vr_pipe_id, None, "VR", "2025-07-15", "Тестовое подключение"
        )
        assert connection_id > 0
        
        # Проверяем подключение
        connection = service.get_well_current_connection(w1)
        assert connection is not None
        assert connection.vr_pipeline_id == vr_pipe_id
        assert connection.mode == "VR"
    
    def test_disconnect_well(self, service, db):
        """Тест отключения скважины от трубопровода."""
        b1 = db.create_block("B_TEST_DISCONNECT", area_m2=1000.0)
        w1 = db.create_well(b1, "VR-1", "VR")
        vr_pipe_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        
        # Подключаем
        service.connect_well_to_pipeline(w1, vr_pipe_id, None, "VR", "2025-07-15")
        
        # Отключаем
        success = service.disconnect_well(w1, "2025-07-16")
        assert success == True
        
        # Проверяем, что отключилась
        connection = service.get_well_current_connection(w1)
        assert connection is None
    
    def test_get_block_pipeline_config(self, service, db):
        """Тест получения конфигурации трубопроводов блока."""
        b1 = db.create_block("B_TEST_CONFIG", area_m2=1000.0)
        
        # Создаём трубопроводы
        vr1 = service.create_vr_pipeline(b1, 1, "ВР-1")
        vr2 = service.create_vr_pipeline(b1, 2, "ВР-2")
        acid1 = service.create_acid_pipeline(b1, 1, vr1, "К-1")
        acid2 = service.create_acid_pipeline(b1, 2, vr2, "К-2")
        
        config = service.get_block_pipeline_config(b1)
        assert config.block_id == b1
        assert len(config.vr_pipelines) == 2
        assert len(config.acid_pipelines) == 2
        assert config.vr_pipelines[0].name == "ВР-1"
        assert config.acid_pipelines[0].name == "К-1"
    
    def test_insert_acid_pipeline_reading(self, service, db):
        """Тест вставки показаний счётчика кислоты."""
        b1 = db.create_block("B_TEST_READING", area_m2=1000.0)
        vr_pipe_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        acid_pipe_id = service.create_acid_pipeline(b1, 1, vr_pipe_id, "К-1")
        
        reading_id = service.insert_acid_pipeline_reading(
            "2025-07-15", acid_pipe_id, 100.0, 150.0, 12.0, 1.0, "Тест"
        )
        assert reading_id > 0
        
        # Проверяем, что вставилось
        readings = service.get_acid_pipeline_readings("2025-07-15", b1)
        assert len(readings) == 1
        assert readings[0].volume_m3 == 50.0  # 150 - 100
        assert readings[0].hours == 12.0
    
    def test_calculate_block_acid_consumption(self, service, db):
        """Тест расчёта потребления кислоты блока."""
        b1 = db.create_block("B_TEST_CONSUMPTION", area_m2=1000.0)
        vr_pipe_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        acid_pipe_id = service.create_acid_pipeline(b1, 1, vr_pipe_id, "К-1")
        
        # Вставляем показания для одного трубопровода
        service.insert_acid_pipeline_reading("2025-07-15", acid_pipe_id, 100.0, 150.0, 12.0)
        
        consumption = service.calculate_block_acid_consumption("2025-07-15", b1)
        assert consumption["status"] == "calculated"
        assert consumption["total_consumption_m3"] == 50.0  # 150 - 100
        assert len(consumption["pipelines"]) == 1
    
    def test_get_pipeline_switching_history(self, service, db):
        """Тест получения истории переключений скважины."""
        b1 = db.create_block("B_TEST_HISTORY", area_m2=1000.0)
        w1 = db.create_well(b1, "VR-1", "VR")
        vr_pipe_id = service.create_vr_pipeline(b1, 1, "ВР-1")
        
        # Подключаем к ВР
        service.connect_well_to_pipeline(w1, vr_pipe_id, None, "VR", "2025-07-15")
        
        # Переключаем на ПР
        service.connect_well_to_pipeline(w1, None, None, "PR", "2025-07-16")
        
        # Получаем историю
        history = service.get_pipeline_switching_history(w1, "2025-07-15", "2025-07-16")
        assert len(history) == 2
        assert history[0]["mode"] == "PR"  # Последнее подключение
        assert history[1]["mode"] == "VR"  # Предыдущее подключение
    
    def test_update_block_pipeline_config(self, service, db):
        """Тест обновления конфигурации трубопроводов блока."""
        b1 = db.create_block("B_TEST_UPDATE_CONFIG", area_m2=1000.0)
        
        # Обновляем конфигурацию
        success = service.update_block_pipeline_config(b1, 3, 3)
        assert success == True
        
        # Проверяем, что обновилось
        config = service.get_block_pipeline_config(b1)
        assert config.vr_pipelines_count == 3
        assert config.acid_pipelines_count == 3

class TestPipelineModels:
    def test_vr_pipeline_creation(self):
        """Тест создания модели трубопровода ВР."""
        pipeline = VRPipeline(
            id=1, block_id=1, pipeline_no=1, name="ВР-1"
        )
        assert pipeline.name == "ВР-1"
        assert pipeline.pipeline_no == 1
        assert pipeline.is_active == True
    
    def test_acid_pipeline_creation(self):
        """Тест создания модели кислотного трубопровода."""
        pipeline = AcidPipeline(
            id=1, block_id=1, pipeline_no=1, vr_pipeline_id=1, name="К-1"
        )
        assert pipeline.name == "К-1"
        assert pipeline.vr_pipeline_id == 1
    
    def test_well_connection_creation(self):
        """Тест создания модели подключения скважины."""
        connection = WellPipelineConnection(
            id=1, well_id=1, vr_pipeline_id=1, acid_pipeline_id=None,
            connection_date="2025-07-15", mode="VR"
        )
        assert connection.mode == "VR"
        assert connection.vr_pipeline_id == 1
        assert connection.acid_pipeline_id is None 