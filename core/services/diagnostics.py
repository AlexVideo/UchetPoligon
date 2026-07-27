from __future__ import annotations

from datetime import date

from core.db.dao import Database, ValidationError
from core.models.diagnostics import DiagnosticResult
from core.services.balance import (
    ACCEPTABLE_MIN_COVERAGE_PERCENT,
    ACCEPTABLE_WELL_DEVIATION_M3H,
    BalanceService,
    _balanced_units,
    _units,
    _value,
    allocate_weighted_limited,
    build_links,
)


TARGET_BASES = {
    "regulation": "Регламент; сценарий при отсутствии регламента",
    "scenario": "Выбранный сценарий",
}


def _metal_kg(debit_m3h: float, metal_mg_l: float | None, hours: float) -> float | None:
    if metal_mg_l is None:
        return None
    return round(max(debit_m3h, 0.0) * hours * metal_mg_l / 1000.0, 3)


class DiagnosticService:
    """Расчётная диагностика ПР/ВР без сохранения результатов в базе."""

    def __init__(self, db: Database):
        self.db = db
        self.balance = BalanceService(db)

    def _analyses_for_pumps(
        self,
        report_date: str,
        pumps,
        stale_days: int,
    ) -> dict[int, dict]:
        pump_ids = {pump.id for pump in pumps}
        block_by_pump: dict[int, int] = {}
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                SELECT w.id,w.block_id
                FROM wells w
                WHERE w.id IN ({})
                """.format(", ".join("?" for _ in pump_ids)),
                sorted(pump_ids),
            )) if pump_ids else []
            block_by_pump = {int(row["id"]): int(row["block_id"]) for row in rows}
            block_ids = sorted(set(block_by_pump.values()))
            analyses = list(con.execute(
                """
                SELECT id,substr(date,1,10) AS date,block_id,well_id,metal_mg_l
                FROM metal_analyses
                WHERE substr(date,1,10)<=?
                  AND block_id IN ({})
                  AND metal_mg_l IS NOT NULL
                ORDER BY substr(date,1,10) DESC,id DESC
                """.format(", ".join("?" for _ in block_ids)),
                (report_date, *block_ids),
            )) if block_ids else []

        latest_well: dict[int, dict] = {}
        latest_block: dict[int, dict] = {}
        for row in analyses:
            if row["well_id"] is None:
                latest_block.setdefault(int(row["block_id"]), row)
            else:
                latest_well.setdefault(int(row["well_id"]), row)

        result: dict[int, dict] = {}
        report_day = date.fromisoformat(report_date)
        for pump in pumps:
            analysis = latest_well.get(pump.id)
            source = "well"
            warning = ""
            if analysis is None:
                analysis = latest_block.get(block_by_pump.get(pump.id, -1))
                source = "block" if analysis is not None else "missing"
                if analysis is not None:
                    warning = (
                        f"ПР {pump.block_no} / {pump.well_no}: индивидуального "
                        f"анализа нет; использован анализ блока от {analysis['date']}"
                    )
                else:
                    warning = (
                        f"ПР {pump.block_no} / {pump.well_no}: анализ металла отсутствует"
                    )
            age_days = None
            if analysis is not None:
                age_days = (report_day - date.fromisoformat(analysis["date"])).days
                if age_days > stale_days:
                    suffix = (
                        f"Анализ ПР {pump.block_no} / {pump.well_no} "
                        f"старше {stale_days} суток ({analysis['date']})"
                    )
                    warning = f"{warning}; {suffix}" if warning else suffix
            result[pump.id] = {
                "metal_mg_l": (
                    float(analysis["metal_mg_l"]) if analysis is not None else None
                ),
                "analysis_date": analysis["date"] if analysis is not None else None,
                "analysis_source": source,
                "analysis_age_days": age_days,
                "analysis_warning": warning,
            }
        return result

    def calculate(
        self,
        scenario_key: str,
        radius_m: float,
        balance_coefficient: float,
        uniform_debit_m3h: float,
        target_basis: str = "regulation",
        hours: float = 24.0,
        stale_days: int = 14,
    ) -> DiagnosticResult:
        if target_basis not in TARGET_BASES:
            raise ValidationError("Неизвестный источник целевого дебита")
        if hours <= 0 or hours > 24:
            raise ValidationError("Период оценки должен быть от 0 до 24 часов")
        data, scenario = self.balance.calculate_one(
            scenario_key,
            radius_m,
            balance_coefficient,
            uniform_debit_m3h,
        )
        pumps = data["pumps"]
        injectors = data["injectors"]
        scenario_pumps = {int(row["id"]): row for row in scenario.pumps}
        scenario_injectors = {int(row["id"]): row for row in scenario.injectors}
        target_debits: dict[int, int] = {}
        target_sources: dict[int, str] = {}
        for pump in pumps:
            scenario_debit = float(scenario_pumps[pump.id]["debit_m3h"])
            if target_basis == "regulation" and pump.regulation_m3h is not None:
                target = float(pump.regulation_m3h)
                source = "Регламент"
            else:
                target = scenario_debit
                source = "Сценарий"
            target_debits[pump.id] = _units(max(target, 0.0))
            target_sources[pump.id] = source

        demands = {
            pump_id: _balanced_units(debit, balance_coefficient)
            for pump_id, debit in target_debits.items()
        }
        actual_caps = {
            injector.id: _units(max(injector.fact_m3h, 0.0))
            for injector in injectors
        }
        links = build_links(pumps, injectors, radius_m, scenario.influence_model)
        _moved, allocation = allocate_weighted_limited(actual_caps, demands, links)
        supplied_units = {
            pump.id: sum(
                amount
                for (_injector_id, pump_id), amount in allocation.items()
                if pump_id == pump.id
            )
            for pump in pumps
        }
        analyses = self._analyses_for_pumps(data["date"], pumps, stale_days)
        result = DiagnosticResult(
            date=data["date"],
            scenario_key=scenario.key,
            scenario_title=scenario.title,
            target_basis=target_basis,
            influence_model=scenario.influence_model,
            radius_m=float(radius_m),
            balance_coefficient=float(balance_coefficient),
            hours=float(hours),
        )
        result.warnings.extend(scenario.warnings)
        result.warnings.extend(
            f"Без координат: {label}" for label in data["missing_coordinates"]
        )
        result.warnings.extend(
            f"Без суточного показателя: {label}" for label in data["missing_readings"]
        )

        rows_by_id: dict[int, dict] = {}
        for pump in pumps:
            target = _value(target_debits[pump.id])
            actual = round(float(pump.fact_m3h), 1)
            required = _value(demands[pump.id])
            supplied = _value(supplied_units[pump.id])
            supported = (
                round(min(target, supplied / balance_coefficient), 1)
                if balance_coefficient else 0.0
            )
            coverage = (
                100.0 if required <= 0 else round(min(100.0, supplied / required * 100), 1)
            )
            lost_debit = round(max(target - actual, 0.0), 1)
            pump_gap = round(max(min(target, supported) - actual, 0.0), 1)
            injector_gap = round(max(target - supported, 0.0), 1)
            if lost_debit <= ACCEPTABLE_WELL_DEVIATION_M3H:
                diagnosis = "Норма"
                recommendation = "РВР не требуется"
            elif (
                pump_gap > ACCEPTABLE_WELL_DEVIATION_M3H
                and injector_gap > ACCEPTABLE_WELL_DEVIATION_M3H
            ):
                diagnosis = "Комбинированная проблема"
                recommendation = "РВР ПР и влияющих ВР"
            elif pump_gap > ACCEPTABLE_WELL_DEVIATION_M3H:
                diagnosis = "Вероятная проблема ПР"
                recommendation = "Обследование / РВР ПР"
            elif injector_gap > ACCEPTABLE_WELL_DEVIATION_M3H:
                diagnosis = "Недостаточная обеспеченность"
                recommendation = "РВР влияющих ВР"
            else:
                diagnosis = "Требуется проверка"
                recommendation = "Проверить замеры и режим"
            analysis = analyses[pump.id]
            lost_metal = _metal_kg(
                lost_debit, analysis["metal_mg_l"], hours
            )
            row = {
                "id": pump.id,
                "block_no": pump.block_no,
                "well_no": pump.well_no,
                "actual_debit_m3h": actual,
                "target_debit_m3h": target,
                "target_source": target_sources[pump.id],
                "supported_debit_m3h": supported,
                "required_injection_m3h": required,
                "supplied_m3h": supplied,
                "coverage_percent": coverage,
                "lost_debit_m3h": lost_debit,
                "pump_gap_m3h": pump_gap,
                "injector_gap_m3h": injector_gap,
                "diagnosis": diagnosis,
                "recommendation": recommendation,
                "lost_metal_kg_day": lost_metal,
                **analysis,
            }
            rows_by_id[pump.id] = row
            result.pumps.append(row)
            result.total_lost_debit_m3h += lost_debit
            if lost_metal is None and lost_debit > 0:
                result.metal_estimate_complete = False
            else:
                result.total_lost_metal_kg_day += lost_metal or 0.0
            if analysis["analysis_warning"]:
                result.warnings.append(analysis["analysis_warning"])
            if pump_gap > ACCEPTABLE_WELL_DEVIATION_M3H:
                result.recommendations.append({
                    "kind": "PR",
                    "block_no": pump.block_no,
                    "well_no": pump.well_no,
                    "current_m3h": actual,
                    "target_m3h": min(target, supported),
                    "recoverable_debit_m3h": pump_gap,
                    "recoverable_metal_kg_day": _metal_kg(
                        pump_gap, analysis["metal_mg_l"], hours
                    ),
                    "calculation_ceiling_m3h": min(target, supported),
                    "excess_avoided_m3h": 0.0,
                    "affected_pumps": [{
                        "block_no": pump.block_no,
                        "well_no": pump.well_no,
                        "recoverable_debit_m3h": pump_gap,
                        "recoverable_metal_kg_day": _metal_kg(
                            pump_gap, analysis["metal_mg_l"], hours
                        ),
                    }],
                    "warning": analysis["analysis_warning"],
                })

        link_pairs = {(link.injector_id, link.pump_id) for link in links}
        for injector in injectors:
            scenario_row = scenario_injectors[injector.id]
            potential = max(
                float(injector.fact_m3h),
                float(scenario_row.get("calculated_m3h") or 0.0),
                float(injector.regulation_m3h or 0.0),
            )
            if potential <= injector.fact_m3h + ACCEPTABLE_WELL_DEVIATION_M3H:
                continue
            simulated_caps = dict(actual_caps)
            simulated_caps[injector.id] = _units(potential)
            _simulated_moved, simulated = allocate_weighted_limited(
                simulated_caps, demands, links
            )
            simulated_supply = {
                pump.id: sum(
                    amount
                    for (_injector_id, pump_id), amount in simulated.items()
                    if pump_id == pump.id
                )
                for pump in pumps
            }
            affected = []
            for pump in pumps:
                if (injector.id, pump.id) not in link_pairs:
                    continue
                base_supported = min(
                    _value(target_debits[pump.id]),
                    _value(supplied_units[pump.id]) / balance_coefficient,
                )
                new_supported = min(
                    _value(target_debits[pump.id]),
                    _value(simulated_supply[pump.id]) / balance_coefficient,
                )
                gain = round(max(new_supported - base_supported, 0.0), 1)
                if gain <= ACCEPTABLE_WELL_DEVIATION_M3H:
                    continue
                pump_row = rows_by_id[pump.id]
                gain = min(gain, pump_row["lost_debit_m3h"])
                if gain <= ACCEPTABLE_WELL_DEVIATION_M3H:
                    continue
                affected.append({
                    "block_no": pump.block_no,
                    "well_no": pump.well_no,
                    "recoverable_debit_m3h": gain,
                    "recoverable_metal_kg_day": _metal_kg(
                        gain, pump_row["metal_mg_l"], hours
                    ),
                })
            if not affected:
                continue
            # Назначаем только тот прирост ВР, который будет одновременно
            # отобран приростом дебита перечисленных ПР. Дополнительная
            # способность обеспечить уже работающие на цели ПР не является
            # полезным приростом и создала бы избыточную закачку.
            useful_extra_injection = _value(sum(
                _balanced_units(
                    _units(row["recoverable_debit_m3h"]),
                    balance_coefficient,
                )
                for row in affected
            ))
            if useful_extra_injection <= ACCEPTABLE_WELL_DEVIATION_M3H:
                continue
            recommended_target = round(
                float(injector.fact_m3h) + useful_extra_injection, 1
            )
            recommended_target = min(recommended_target, round(potential, 1))
            excess_avoided = round(max(potential - recommended_target, 0.0), 1)
            known_metal = [
                row["recoverable_metal_kg_day"]
                for row in affected
                if row["recoverable_metal_kg_day"] is not None
            ]
            result.recommendations.append({
                "kind": "VR",
                "block_no": injector.block_no,
                "well_no": injector.well_no,
                "current_m3h": round(float(injector.fact_m3h), 1),
                "target_m3h": recommended_target,
                "calculation_ceiling_m3h": round(potential, 1),
                "excess_avoided_m3h": excess_avoided,
                "recoverable_debit_m3h": round(
                    sum(row["recoverable_debit_m3h"] for row in affected), 1
                ),
                "recoverable_metal_kg_day": (
                    round(sum(known_metal), 3) if known_metal else None
                ),
                "affected_pumps": affected,
                "warning": (
                    "Оценка металла неполная: нет анализа для части ПР"
                    if len(known_metal) != len(affected) else ""
                ),
            })
        result.pumps.sort(
            key=lambda row: (
                row["lost_metal_kg_day"] is not None,
                row["lost_metal_kg_day"] or 0.0,
                row["lost_debit_m3h"],
            ),
            reverse=True,
        )
        result.recommendations.sort(
            key=lambda row: (
                row["recoverable_metal_kg_day"] is not None,
                row["recoverable_metal_kg_day"] or 0.0,
                row["recoverable_debit_m3h"],
            ),
            reverse=True,
        )
        # Несколько ВР могут влиять на одну и ту же ПР. Формируем единый план:
        # вклад каждой следующей ВР ограничивается ещё не закрытым дефицитом,
        # поэтому суммы в рекомендациях не дублируют один и тот же прирост.
        pump_by_identity = {
            (row["block_no"], row["well_no"]): row for row in result.pumps
        }
        remaining_injector_gap = {
            row["id"]: _units(row["injector_gap_m3h"]) for row in result.pumps
        }
        coordinated: list[dict] = []
        for recommendation in result.recommendations:
            if recommendation["kind"] != "VR":
                coordinated.append(recommendation)
                continue
            assigned = []
            for affected_row in recommendation["affected_pumps"]:
                pump = pump_by_identity.get(
                    (affected_row["block_no"], affected_row["well_no"])
                )
                if pump is None:
                    continue
                available = remaining_injector_gap.get(pump["id"], 0)
                gain_units = min(
                    _units(affected_row["recoverable_debit_m3h"]),
                    available,
                )
                if gain_units <= _units(ACCEPTABLE_WELL_DEVIATION_M3H):
                    continue
                remaining_injector_gap[pump["id"]] = available - gain_units
                gain = _value(gain_units)
                assigned.append({
                    "block_no": pump["block_no"],
                    "well_no": pump["well_no"],
                    "recoverable_debit_m3h": gain,
                    "recoverable_metal_kg_day": _metal_kg(
                        gain, pump["metal_mg_l"], hours
                    ),
                })
            if not assigned:
                continue
            extra_injection_units = sum(
                _balanced_units(
                    _units(row["recoverable_debit_m3h"]),
                    balance_coefficient,
                )
                for row in assigned
            )
            recommendation["affected_pumps"] = assigned
            recommendation["recoverable_debit_m3h"] = round(
                sum(row["recoverable_debit_m3h"] for row in assigned), 1
            )
            known_metal = [
                row["recoverable_metal_kg_day"]
                for row in assigned
                if row["recoverable_metal_kg_day"] is not None
            ]
            recommendation["recoverable_metal_kg_day"] = (
                round(sum(known_metal), 3) if known_metal else None
            )
            recommendation["target_m3h"] = round(
                recommendation["current_m3h"] + _value(extra_injection_units),
                1,
            )
            recommendation["excess_avoided_m3h"] = round(max(
                recommendation["calculation_ceiling_m3h"]
                - recommendation["target_m3h"],
                0.0,
            ), 1)
            warning_parts = []
            if len(known_metal) != len(assigned):
                warning_parts.append(
                    "Оценка металла неполная: нет анализа для части ПР"
                )
            if recommendation["excess_avoided_m3h"] > 0:
                warning_parts.append(
                    f"Не увеличивать приёмистость выше "
                    f"{recommendation['target_m3h']:.1f} м³/ч"
                )
            recommendation["warning"] = "; ".join(warning_parts)
            coordinated.append(recommendation)
        result.recommendations = coordinated
        result.recommendations.sort(
            key=lambda row: (
                row["recoverable_metal_kg_day"] is not None,
                row["recoverable_metal_kg_day"] or 0.0,
                row["recoverable_debit_m3h"],
            ),
            reverse=True,
        )
        result.total_lost_debit_m3h = round(result.total_lost_debit_m3h, 1)
        result.total_lost_metal_kg_day = round(
            result.total_lost_metal_kg_day, 3
        )
        if any(
            row["coverage_percent"] < ACCEPTABLE_MIN_COVERAGE_PERCENT
            for row in result.pumps
        ):
            result.warnings.append(
                "Есть ПР с обеспеченностью ниже допустимого порога "
                f"{ACCEPTABLE_MIN_COVERAGE_PERCENT:.1f} %"
            )
        return result
