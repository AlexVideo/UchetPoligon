from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, List
from .common import DateStr

@dataclass
class DailyReading:
    """Ежедневные показания скважины."""
    id: Optional[int]
    date: DateStr
    block_id: int
    well_id: int
    
    # Время съёма показаний
    reading_time: Optional[str] = None  # HH:MM
    reading_time_prev: Optional[str] = None  # HH:MM предыдущего съёма
    
    # Показания ВР скважин
    vr_volume_m3: Optional[float] = None
    vr_hours: Optional[float] = None
    vr_downtime_h: Optional[float] = None
    
    # Показания ПР скважин
    pr_counter_prev_eff: Optional[float] = None
    pr_counter_curr: Optional[float] = None
    pr_hours: Optional[float] = None
    pr_downtime_h: Optional[float] = None
    
    # Показания кислоты (если скважина ВР)
    acid_counter_prev: Optional[float] = None
    acid_counter_curr: Optional[float] = None
    acid_hours: Optional[float] = None
    acid_downtime_h: Optional[float] = None
    
    # Расчётные показатели
    daily_pr_debit_m3h: Optional[float] = None  # среднесуточный дебит ПР
    daily_vr_injectivity_m3h: Optional[float] = None  # среднесуточная приемистость ВР
    daily_acid_consumption_m3h: Optional[float] = None  # среднесуточный расход кислоты
    
    # Дополнительные поля
    comment: Optional[str] = None
    status: str = "draft"  # draft, validated, reconciled, approved
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    validated_by: Optional[str] = None
    validated_at: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None

@dataclass
class AcidPipelineReading:
    """Показания счётчика кислоты по трубопроводу."""
    id: Optional[int]
    date: DateStr
    acid_pipeline_id: int
    reading_time: str  # HH:MM
    reading_time_prev: str  # HH:MM предыдущего съёма
    
    # Показания счётчика
    counter_prev: float
    counter_curr: float
    
    # Время работы и остановок
    hours_worked: float
    downtime_h: float = 0.0
    
    # Расчётные показатели
    daily_consumption_m3: Optional[float] = None
    daily_consumption_tons: Optional[float] = None
    concentration_percent: Optional[float] = None
    
    # Статус
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None

@dataclass
class AcidLevel:
    """Уровень кислоты в ёмкости."""
    id: Optional[int]
    date: DateStr
    tank_id: int
    level_mm: float
    temperature_c: Optional[float] = None
    volume_m3: Optional[float] = None  # расчётный по градуировке
    note: Optional[str] = None
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None

@dataclass
class AcidDelivery:
    """Приход кислоты на склад."""
    id: Optional[int]
    date: DateStr
    delivery_no: str  # номер поставки
    volume_m3: float
    concentration_percent: float
    supplier: Optional[str] = None
    note: Optional[str] = None
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None

@dataclass
class AcidConsumption:
    """Расход кислоты по направлениям."""
    id: Optional[int]
    date: DateStr
    direction: str  # "polygon" или "workshop"
    
    # Расходомер
    flowmeter_prev: Optional[float] = None
    flowmeter_curr: Optional[float] = None
    flowmeter_volume_m3: Optional[float] = None
    
    # Расчётный расход (для полигона)
    calculated_volume_m3: Optional[float] = None
    
    # Контроль
    deviation_percent: Optional[float] = None
    note: Optional[str] = None
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None

@dataclass
class DailySummary:
    """Свод по всему полигону за отчётные сутки."""
    id: Optional[int]
    date: DateStr
    total_vr_volume_m3: float = 0.0
    total_pr_volume_m3: float = 0.0
    total_acid_consumption_m3: float = 0.0
    total_acid_consumption_tons: float = 0.0
    acid_polygon_m3: float = 0.0
    acid_workshop_m3: float = 0.0
    vr_collector_1_volume_m3: float = 0.0
    vr_collector_2_volume_m3: float = 0.0
    acid_collector_1_volume_m3: float = 0.0
    acid_collector_1_tons: float = 0.0
    acid_collector_2_volume_m3: float = 0.0
    acid_collector_2_tons: float = 0.0
    avg_acid_concentration_percent: float = 0.0
    status: str = "draft"  # draft, validated, reconciled, approved
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    validated_by: Optional[str] = None
    validated_at: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    operator_comment: Optional[str] = None
    dispatcher_comment: Optional[str] = None
    technologist_comment: Optional[str] = None

@dataclass
class Downtime:
    """Простои оборудования."""
    id: Optional[int]
    date: DateStr
    block_id: int
    downtime_type: str  # "PR", "VR", "ACID"
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    duration_h: float
    reason: str
    well_id: Optional[int] = None  # если простой скважины
    acid_pipeline_id: Optional[int] = None  # если простой кислотного трубопровода
    note: Optional[str] = None
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None
