from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BalanceWell:
    id: int
    well_no: str
    kind: str
    x: float
    y: float
    fact_m3h: float
    block_no: str = ""
    regulation_m3h: float | None = None
    max_current_m3h: float | None = None


@dataclass(frozen=True)
class BalanceLink:
    injector_id: int
    pump_id: int
    distance_m: float
    weight: float


@dataclass
class BalanceScenarioResult:
    key: str
    title: str
    direction: str
    influence_model: str
    status: str
    message: str
    pumps: list[dict] = field(default_factory=list)
    injectors: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_pump_m3h: float = 0.0
    total_required_injection_m3h: float = 0.0
    total_injection_m3h: float = 0.0
    deficit_m3h: float = 0.0
    unused_injection_m3h: float = 0.0
