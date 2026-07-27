from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from .common import DateStr

@dataclass
class MetalAnalysis:
    """Анализ металлов в продуктивном растворе."""
    id: Optional[int]
    date: DateStr
    block_id: int
    well_id: Optional[int] = None  # если анализ по скважине
    
    # Металлы (мг/л)
    fe_mg_l: Optional[float] = None
    cu_mg_l: Optional[float] = None
    ni_mg_l: Optional[float] = None
    co_mg_l: Optional[float] = None
    zn_mg_l: Optional[float] = None
    mn_mg_l: Optional[float] = None
    al_mg_l: Optional[float] = None
    
    # Общие показатели
    total_metals_mg_l: Optional[float] = None
    ph: Optional[float] = None               # pH раствора
    
    # Статус
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    validated_by: Optional[str] = None
    validated_at: Optional[str] = None

@dataclass
class AcidAnalysis:
    """Анализ кислоты."""
    id: Optional[int]
    date: DateStr
    block_id: int
    acid_pipeline_id: Optional[int] = None  # если анализ по трубопроводу
    
    # Концентрация
    concentration_percent: float  # концентрация H2SO4 в %
    
    # Плотность и температура
    density_kgm3: Optional[float] = None  # плотность кг/м³
    temperature_c: Optional[float] = None  # температура °C
    
    # Примеси
    fe_impurity_gpl: Optional[float] = None  # железо г/л
    other_impurities: Optional[str] = None   # другие примеси
    
    # Статус
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    validated_by: Optional[str] = None
    validated_at: Optional[str] = None

@dataclass
class BlockAnalysis:
    """Сводный анализ по блоку."""
    id: Optional[int]
    date: DateStr
    block_id: int
    
    # Металлы (средние по блоку)
    avg_fe_mg_l: Optional[float] = None
    avg_cu_mg_l: Optional[float] = None
    avg_ni_mg_l: Optional[float] = None
    avg_co_mg_l: Optional[float] = None
    avg_zn_mg_l: Optional[float] = None
    avg_mn_mg_l: Optional[float] = None
    avg_al_mg_l: Optional[float] = None
    
    # Кислота (средняя по блоку)
    avg_acid_concentration_percent: Optional[float] = None
    
    # Статус
    status: str = "draft"
    created_by: Optional[str] = None
    created_at: Optional[str] = None
    validated_by: Optional[str] = None
    validated_at: Optional[str] = None
