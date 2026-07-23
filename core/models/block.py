from __future__ import annotations
from dataclasses import dataclass
from .common import DateStr

@dataclass
class Block:
    """Блок полигона."""
    id: int | None
    block_no: str
    
    # Основные атрибуты
    flank: str | None = None  # Фланг
    vl: str | None = None     # Участок
    cell: str | None = None   # Ячейка ВЛ
    
    # Геометрические характеристики
    area_m2: float | None = None
    horizon_power: float | None = None
    ore_mass_t: float | None = None
    shape_wkt: str | None = None
    
    # Режим работы
    regime: str | None = None
    
    # Трубопроводы
    vr_pipelines_count: int = 2  # количество трубопроводов ВР
    acid_pipelines_count: int = 2  # количество трубопроводов кислоты
    
    # Склад кислоты
    acid_warehouse_id: int | None = None  # ID склада кислоты
    
    # Дополнительные атрибуты
    grm_power: float | None = None  # Мощность ГРМ
    reserves_volume: float | None = None  # Объём запасов
    
    # Статус
    status: str = "active"
    created_at: str | None = None
    updated_at: str | None = None

@dataclass
class BlockModeInterval:
    """Интервал режима работы блока."""
    block_id: int
    mode: str
    date_from: DateStr
    date_to: DateStr | None = None
    note: str | None = None

@dataclass
class AcidWarehouse:
    """Склад кислоты."""
    id: int | None
    name: str
    location: str | None = None
    capacity_m3: float | None = None
    status: str = "active"
    created_at: str | None = None

@dataclass
class RepairWork:
    """Ремонтно-восстановительные работы."""
    id: int | None
    date: DateStr
    block_id: int
    well_id: int | None = None  # если РВР по скважине
    
    # Тип РВР
    repair_type_id: int
    repair_type_name: str | None = None
    
    # Время выполнения
    start_time: str  # HH:MM
    end_time: str    # HH:MM
    duration_h: float
    
    # Описание
    description: str | None = None
    cost: float | None = None  # стоимость из справочника
    
    # Статус
    status: str = "completed"
    created_by: str | None = None
    created_at: str | None = None

@dataclass
class RepairWorkType:
    """Тип ремонтно-восстановительных работ."""
    id: int | None
    name: str
    description: str | None = None
    
    # Характеристики
    duration_h: float  # средняя длительность в часах
    cost: float        # стоимость в рублях
    
    # Визуализация
    color: str         # цвет для легенды (hex)
    
    # Статус
    status: str = "active"
    created_at: str | None = None
