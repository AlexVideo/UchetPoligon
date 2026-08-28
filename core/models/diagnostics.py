from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DiagnosticResult:
    date: str
    scenario_key: str
    scenario_title: str
    target_basis: str
    influence_model: str
    radius_m: float
    balance_coefficient: float
    hours: float
    pumps: list[dict] = field(default_factory=list)
    recommendations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_lost_debit_m3h: float = 0.0
    total_lost_metal_kg_day: float = 0.0
    metal_estimate_complete: bool = True
