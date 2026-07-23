from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from .common import DateStr

@dataclass
class VRPipeline:
    """Трубопровод ВР на блоке."""
    id: Optional[int]
    block_id: int
    pipeline_no: int  # 1, 2, 3...
    name: str  # "ВР-1", "ВР-2"
    is_active: bool = True
    created_at: Optional[str] = None

@dataclass
class AcidPipeline:
    """Трубопровод кислоты на блоке."""
    id: Optional[int]
    block_id: int
    pipeline_no: int  # 1, 2
    vr_pipeline_id: int  # к какому ВР подключен
    name: str  # "К-1", "К-2"
    is_active: bool = True
    created_at: Optional[str] = None
    regulation_acid_rate_m3h: Optional[float] = None
    regulation_acidity_gpl: Optional[float] = None

@dataclass
class WellPipelineConnection:
    """Подключение скважины к трубопроводу."""
    id: Optional[int]
    well_id: int
    vr_pipeline_id: Optional[int]  # NULL = подключена к ПР
    acid_pipeline_id: Optional[int]  # NULL = не подключена к кислоте
    connection_date: DateStr
    mode: str  # "VR", "PR", "VR+ACID", "PR+ACID"
    disconnection_date: Optional[DateStr] = None  # NULL = активно
    note: Optional[str] = None
    created_at: Optional[str] = None

@dataclass
class AcidPipelineReading:
    """Показания счётчика кислоты по трубопроводу."""
    id: Optional[int]
    date: DateStr
    acid_pipeline_id: int
    counter_prev_eff: Optional[float] = None
    counter_curr: Optional[float] = None
    volume_m3: Optional[float] = None
    hours: Optional[float] = None
    downtime_h: Optional[float] = None
    note: Optional[str] = None
    created_at: Optional[str] = None
    reading_time: Optional[str] = None
    reading_time_prev: Optional[str] = None
    density_t_per_m3: Optional[float] = 1.82

@dataclass
class PipelineConfiguration:
    """Конфигурация трубопроводов блока."""
    block_id: int
    vr_pipelines_count: int = 2
    acid_pipelines_count: int = 2
    vr_pipelines: list[VRPipeline] = None
    acid_pipelines: list[AcidPipeline] = None
    
    def __post_init__(self):
        if self.vr_pipelines is None:
            self.vr_pipelines = []
        if self.acid_pipelines is None:
            self.acid_pipelines = [] 
