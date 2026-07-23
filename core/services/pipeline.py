from __future__ import annotations
from typing import Dict, Any, List, Optional
from core.db.dao import Database
from core.services.well_order import WellOrderService
from core.models.pipeline import (
    VRPipeline, AcidPipeline, WellPipelineConnection, 
    AcidPipelineReading, PipelineConfiguration
)

class PipelineService:
    """Сервис для управления трубопроводами и подключениями скважин."""
    
    def __init__(self, db: Database):
        self.db = db
        self.well_order = WellOrderService(db)
    
    def get_block_pipeline_config(self, block_id: int) -> PipelineConfiguration:
        """Получает конфигурацию трубопроводов блока."""
        with self.db.connect() as con:
            # Основная информация о блоке
            block_row = con.execute("""
                SELECT vr_pipelines_count, acid_pipelines_count 
                FROM blocks WHERE id = ?
            """, (block_id,)).fetchone()
            
            if not block_row:
                raise ValueError(f"Блок {block_id} не найден")
            
            config = PipelineConfiguration(
                block_id=block_id,
                vr_pipelines_count=block_row['vr_pipelines_count'] or 2,
                acid_pipelines_count=block_row['acid_pipelines_count'] or 2
            )
            
            # Трубопроводы ВР
            vr_rows = list(con.execute("""
                SELECT * FROM vr_pipelines 
                WHERE block_id = ? AND is_active = 1
                ORDER BY pipeline_no
            """, (block_id,)))
            
            config.vr_pipelines = [VRPipeline(**row) for row in vr_rows]
            
            # Трубопроводы кислоты
            acid_rows = list(con.execute("""
                SELECT * FROM acid_pipelines 
                WHERE block_id = ? AND is_active = 1
                ORDER BY pipeline_no
            """, (block_id,)))
            
            config.acid_pipelines = [AcidPipeline(**row) for row in acid_rows]
            
            return config
    
    def create_vr_pipeline(self, block_id: int, pipeline_no: int, name: str) -> int:
        """Создаёт новый трубопровод ВР."""
        with self.db.connect() as con:
            cursor = con.execute("""
                INSERT INTO vr_pipelines (block_id, pipeline_no, name)
                VALUES (?, ?, ?)
            """, (block_id, pipeline_no, name))
            return cursor.lastrowid
    
    def create_acid_pipeline(self, block_id: int, pipeline_no: int, 
                           vr_pipeline_id: int, name: str) -> int:
        """Создаёт новый трубопровод кислоты."""
        with self.db.connect() as con:
            cursor = con.execute("""
                INSERT INTO acid_pipelines (block_id, pipeline_no, vr_pipeline_id, name)
                VALUES (?, ?, ?, ?)
            """, (block_id, pipeline_no, vr_pipeline_id, name))
            return cursor.lastrowid
    
    def connect_well_to_pipeline(self, well_id: int, vr_pipeline_id: Optional[int],
                               acid_pipeline_id: Optional[int], mode: str,
                               connection_date: str, note: str = None) -> int:
        """Подключает скважину к трубопроводу."""
        # Сначала отключаем текущее подключение
        self.disconnect_well(well_id, connection_date)
        
        with self.db.connect() as con:
            cursor = con.execute("""
                INSERT INTO well_pipeline_connections 
                (well_id, vr_pipeline_id, acid_pipeline_id, mode, connection_date, note)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (well_id, vr_pipeline_id, acid_pipeline_id, mode, connection_date, note))
            return cursor.lastrowid
    
    def disconnect_well(self, well_id: int, disconnection_date: str) -> bool:
        """Отключает скважину от трубопровода."""
        with self.db.connect() as con:
            con.execute("""
                UPDATE well_pipeline_connections 
                SET disconnection_date = ?
                WHERE well_id = ? AND disconnection_date IS NULL
            """, (disconnection_date, well_id))
            return True
    
    def get_well_current_connection(self, well_id: int) -> Optional[WellPipelineConnection]:
        """Получает текущее подключение скважины."""
        with self.db.connect() as con:
            row = con.execute("""
                SELECT * FROM well_pipeline_connections
                WHERE well_id = ? AND disconnection_date IS NULL
                ORDER BY connection_date DESC
                LIMIT 1
            """, (well_id,)).fetchone()
            
            return WellPipelineConnection(**row) if row else None
    
    def get_block_current_connections(self, block_id: int) -> List[Dict[str, Any]]:
        """Получает текущие подключения всех скважин блока."""
        with self.db.connect() as con:
            rows = list(con.execute("""
                SELECT 
                    w.id AS well_id, w.well_no, w.type as well_type,
                    vp.pipeline_no as vr_pipeline_no, vp.name as vr_pipeline_name,
                    ap.pipeline_no as acid_pipeline_no, ap.name as acid_pipeline_name,
                    wpc.mode, wpc.connection_date, wpc.note
                FROM wells w
                LEFT JOIN well_pipeline_connections wpc ON w.id = wpc.well_id 
                    AND wpc.disconnection_date IS NULL
                LEFT JOIN vr_pipelines vp ON wpc.vr_pipeline_id = vp.id
                LEFT JOIN acid_pipelines ap ON wpc.acid_pipeline_id = ap.id
                WHERE w.block_id = ?
            """, (block_id,)))
        return self.well_order.sort_mixed_rows([dict(row) for row in rows], block_id)
    
    def insert_acid_pipeline_reading(self, date: str, acid_pipeline_id: int,
                                   counter_prev_eff: float, counter_curr: float,
                                   hours: float, downtime_h: float = 0.0,
                                   note: str = None) -> int:
        """Вставляет показания счётчика кислоты по трубопроводу."""
        # Вычисляем объём
        volume_m3 = counter_curr - counter_prev_eff if counter_curr >= counter_prev_eff else 0.0
        
        with self.db.connect() as con:
            cursor = con.execute("""
                INSERT OR REPLACE INTO acid_pipeline_readings
                (date, acid_pipeline_id, counter_prev_eff, counter_curr, 
                 volume_m3, hours, downtime_h, note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (date, acid_pipeline_id, counter_prev_eff, counter_curr,
                  volume_m3, hours, downtime_h, note))
            return cursor.lastrowid
    
    def get_acid_pipeline_readings(self, date: str, block_id: int) -> List[AcidPipelineReading]:
        """Получает показания счётчиков кислоты блока за дату."""
        with self.db.connect() as con:
            rows = list(con.execute("""
                SELECT apr.* FROM acid_pipeline_readings apr
                JOIN acid_pipelines ap ON apr.acid_pipeline_id = ap.id
                WHERE apr.date = ? AND ap.block_id = ?
                ORDER BY ap.pipeline_no
            """, (date, block_id)))
            
            return [AcidPipelineReading(**row) for row in rows]
    
    def calculate_block_acid_consumption(self, date: str, block_id: int) -> Dict[str, Any]:
        """Рассчитывает потребление кислоты блока по трубопроводам."""
        readings = self.get_acid_pipeline_readings(date, block_id)
        
        if not readings:
            return {
                "date": date,
                "block_id": block_id,
                "total_consumption_m3": 0.0,
                "pipelines": [],
                "status": "no_data"
            }
        
        total_consumption = sum(r.volume_m3 or 0.0 for r in readings)
        pipelines_data = []
        
        for reading in readings:
            # Получаем информацию о трубопроводе
            with self.db.connect() as con:
                pipeline_info = con.execute("""
                    SELECT ap.name as acid_name, vp.name as vr_name
                    FROM acid_pipelines ap
                    JOIN vr_pipelines vp ON ap.vr_pipeline_id = vp.id
                    WHERE ap.id = ?
                """, (reading.acid_pipeline_id,)).fetchone()
            
            pipelines_data.append({
                "pipeline_id": reading.acid_pipeline_id,
                "acid_pipeline_name": pipeline_info['acid_name'] if pipeline_info else "N/A",
                "vr_pipeline_name": pipeline_info['vr_name'] if pipeline_info else "N/A",
                "volume_m3": reading.volume_m3 or 0.0,
                "hours": reading.hours or 0.0,
                "downtime_h": reading.downtime_h or 0.0
            })
        
        return {
            "date": date,
            "block_id": block_id,
            "total_consumption_m3": total_consumption,
            "pipelines": pipelines_data,
            "status": "calculated"
        }
    
    def get_pipeline_switching_history(self, well_id: int, 
                                     start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Получает историю переключений скважины между трубопроводами."""
        with self.db.connect() as con:
            rows = list(con.execute("""
                SELECT 
                    wpc.connection_date, wpc.disconnection_date,
                    vp.name as vr_pipeline_name,
                    ap.name as acid_pipeline_name,
                    wpc.mode, wpc.note
                FROM well_pipeline_connections wpc
                LEFT JOIN vr_pipelines vp ON wpc.vr_pipeline_id = vp.id
                LEFT JOIN acid_pipelines ap ON wpc.acid_pipeline_id = ap.id
                WHERE wpc.well_id = ? 
                    AND wpc.connection_date BETWEEN ? AND ?
                ORDER BY wpc.connection_date DESC
            """, (well_id, start_date, end_date)))
            
            return [dict(row) for row in rows]
    
    def update_block_pipeline_config(self, block_id: int, 
                                   vr_pipelines_count: int, 
                                   acid_pipelines_count: int) -> bool:
        """Обновляет конфигурацию трубопроводов блока."""
        try:
            with self.db.connect() as con:
                con.execute("""
                    UPDATE blocks 
                    SET vr_pipelines_count = ?, acid_pipelines_count = ?
                    WHERE id = ?
                """, (vr_pipelines_count, acid_pipelines_count, block_id))
                return True
        except Exception as e:
            print(f"Ошибка обновления конфигурации блока: {e}")
            return False 
