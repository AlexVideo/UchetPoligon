from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Iterable

from core.db.dao import Database
from core.services.regulations import RegulationService


def _sum(values: Iterable[float | None]) -> float:
    return sum(float(value or 0) for value in values)


class DashboardService:
    """Расчёт центрального оперативного отчёта за одни сутки."""

    def __init__(self, db: Database):
        self.db = db
        self.regulations = RegulationService(db)

    def get_open_date(self, today: date | None = None) -> str:
        today = today or date.today()
        with self.db.connect() as con:
            latest = con.execute(
                """
                SELECT date, status FROM daily_summaries
                ORDER BY date DESC LIMIT 1
                """
            ).fetchone()
        if latest:
            if latest["status"] == "approved":
                return (date.fromisoformat(latest["date"]) + timedelta(days=1)).isoformat()
            return latest["date"]
        return (today - timedelta(days=1)).isoformat()

    def filter_values(self) -> dict[str, list[tuple[str, Any]]]:
        with self.db.connect() as con:
            blocks = list(con.execute(
                """
                SELECT DISTINCT b.flank, COALESCE(vc.name, b.cell) AS cell
                FROM blocks b LEFT JOIN vl_cells vc ON vc.id=b.vl_cell_id
                WHERE COALESCE(b.status, 'active')='active'
                """
            ))
            warehouses = list(
                con.execute(
                    "SELECT id, name FROM acid_warehouses WHERE status='active' ORDER BY name"
                )
            )
            sites = list(con.execute(
                "SELECT id, name FROM production_sites WHERE status='active' ORDER BY sort_order, name"
            ))
        return {
            "flanks": sorted({(row["flank"], row["flank"]) for row in blocks if row["flank"]}),
            "cells": sorted({(row["cell"], row["cell"]) for row in blocks if row["cell"]}),
            "warehouses": [(row["name"], row["id"]) for row in warehouses],
            "sites": [(row["name"], row["id"]) for row in sites],
        }

    def block_summaries(
        self,
        day: str,
        flank: str | None = None,
        warehouse_id: int | None = None,
        cell: str | None = None,
        site_id: int | None = None,
    ) -> list[dict]:
        from core.services.acid import AcidService

        effective_densities = AcidService(self.db).warehouse_effective_densities(day)
        self.regulations.ensure_day(day)
        clauses = [
            "COALESCE(b.status, 'active')='active'",
            "COALESCE(b.dashboard_hidden, 0)=0",
        ]
        params: list[Any] = []
        for column, value in (
            ("b.flank", flank),
            ("b.acid_warehouse_id", warehouse_id),
            ("COALESCE(vc.name, b.cell)", cell),
            ("b.site_id", site_id),
        ):
            if value is not None:
                clauses.append(f"{column}=?")
                params.append(value)
        where = " AND ".join(clauses)
        with self.db.connect() as con:
            blocks = list(
                con.execute(
                    f"""
                    SELECT b.*, aw.name AS warehouse_name,
                           COALESCE(vc.name, b.cell) AS effective_cell,
                           ps.name AS site_name
                    FROM blocks b
                    LEFT JOIN acid_warehouses aw ON aw.id=b.acid_warehouse_id
                    LEFT JOIN vl_cells vc ON vc.id=b.vl_cell_id
                    LEFT JOIN production_sites ps ON ps.id=b.site_id
                    WHERE {where}
                    ORDER BY b.dashboard_order, b.block_no
                    """,
                    params,
                )
            )
            reading_rows = list(
                con.execute(
                    """
                    SELECT dr.*, w.well_no,
                           COALESCE(
                             (SELECT h.mode FROM well_mode_history h
                              WHERE h.well_id=w.id AND h.date_from<=?
                                AND (h.date_to IS NULL OR h.date_to>=?)
                              ORDER BY h.date_from DESC, h.id DESC LIMIT 1),
                             NULLIF(w.current_mode, ''), w.type
                           ) AS mode
                    FROM daily_readings dr
                    JOIN wells w ON w.id=dr.well_id
                    WHERE dr.date=?
                    """,
                    (day, day, day),
                )
            )
            allocations = {
                row["block_id"]: float(row["acid_tons"])
                for row in con.execute(
                    "SELECT block_id, acid_tons FROM acid_distribution WHERE date=?",
                    (day,),
                )
            }
            acid_state = con.execute(
                "SELECT status FROM acid_day_status WHERE date=?", (day,)
            ).fetchone()
            use_final_acid = bool(
                acid_state and acid_state["status"] in ("reconciled", "approved")
            )
            well_regulations: dict[int, dict[str, float]] = defaultdict(
                lambda: {"VR": 0.0, "PR": 0.0}
            )
            for row in con.execute(
                """
                SELECT block_id, well_type, SUM(target_m3h) AS target_m3h
                FROM daily_well_regulations WHERE date=?
                GROUP BY block_id, well_type
                """,
                (day,),
            ):
                well_regulations[row["block_id"]][row["well_type"]] = float(
                    row["target_m3h"] or 0
                )
            analyses = {
                block["id"]: con.execute(
                    """
                    SELECT metal_mg_l, date FROM metal_analyses
                    WHERE block_id=? AND well_id IS NULL AND date<=?
                      AND metal_mg_l IS NOT NULL
                    ORDER BY date DESC, id DESC LIMIT 1
                    """,
                    (block["id"], day),
                ).fetchone()
                for block in blocks
            }
            effective_well_analyses = {}
            for reading in reading_rows:
                if reading["mode"] != "PR":
                    continue
                effective_well_analyses[reading["well_id"]] = con.execute(
                    """
                    SELECT metal_mg_l,date,well_id FROM metal_analyses
                    WHERE block_id=? AND (well_id IS NULL OR well_id=?)
                      AND substr(date,1,10)<=?
                      AND metal_mg_l IS NOT NULL
                    ORDER BY substr(date,1,10) DESC,
                             CASE WHEN well_id=? THEN 1 ELSE 0 END DESC,
                             id DESC LIMIT 1
                    """,
                    (
                        reading["block_id"], reading["well_id"], day,
                        reading["well_id"],
                    ),
                ).fetchone()
            collectors = list(
                con.execute(
                    """
                    SELECT ap.block_id, ap.name,
                           b.acid_warehouse_id AS warehouse_id,
                           COALESCE(dcr.target_gpl, ap.regulation_acidity_gpl)
                             AS regulation_acidity_gpl,
                           apr.counter_prev_eff, apr.counter_curr, apr.volume_m3,
                           apr.hours, apr.downtime_h,
                           (SELECT SUM(dr.vr_volume_m3)
                            FROM well_pipeline_connections wpc
                            JOIN daily_readings dr ON dr.well_id=wpc.well_id
                            WHERE wpc.vr_pipeline_id=ap.vr_pipeline_id
                              AND dr.date=?) AS solution_volume_m3
                    FROM acid_pipelines ap
                    JOIN blocks b ON b.id=ap.block_id
                    LEFT JOIN daily_collector_regulations dcr
                      ON dcr.acid_pipeline_id=ap.id AND dcr.date=?
                    LEFT JOIN acid_pipeline_readings apr
                      ON apr.acid_pipeline_id=ap.id AND apr.date=?
                    WHERE ap.is_active=1 ORDER BY ap.block_id, ap.pipeline_no
                    """,
                    (day, day, day),
                )
            )
            for collector in collectors:
                collector["density_t_per_m3"] = (
                    effective_densities.get(collector["warehouse_id"], 1820.0)
                    / 1000.0
                )

        readings_by_block: dict[int, list[dict]] = defaultdict(list)
        for reading in reading_rows:
            readings_by_block[reading["block_id"]].append(reading)
        collectors_by_block: dict[int, list[dict]] = defaultdict(list)
        for collector in collectors:
            collectors_by_block[collector["block_id"]].append(collector)

        result = []
        for block in blocks:
            rows = readings_by_block[block["id"]]
            vr_rows = [row for row in rows if row["mode"] == "VR"]
            pr_rows = [row for row in rows if row["mode"] == "PR"]
            vr_volume = _sum(row["vr_volume_m3"] for row in vr_rows)
            pr_volume = _sum(
                max(float(row["pr_counter_curr"] or 0) - float(row["pr_counter_prev_eff"] or 0), 0)
                for row in pr_rows
            )
            vr_hours_values = [
                max(float(row["vr_hours"] or 0) - float(row["vr_downtime_h"] or 0), 0)
                for row in vr_rows
            ]
            pr_hours_values = [
                max(float(row["pr_hours"] or 0) - float(row["pr_downtime_h"] or 0), 0)
                for row in pr_rows
            ]
            vr_rate_values = [
                float(row["daily_vr_injectivity_m3h"])
                for row in vr_rows
                if row["daily_vr_injectivity_m3h"] is not None
            ]
            pr_rate_values = [
                float(row["daily_pr_debit_m3h"])
                for row in pr_rows
                if row["daily_pr_debit_m3h"] is not None
            ]
            vr_avg_hours = (
                sum(vr_hours_values) / len(vr_hours_values) if vr_hours_values else None
            )
            pr_avg_hours = (
                sum(pr_hours_values) / len(pr_hours_values) if pr_hours_values else None
            )
            hourly_injectivity = (
                sum(vr_rate_values)
                if vr_rate_values
                else (vr_volume / vr_avg_hours if vr_avg_hours else None)
            )
            hourly_debit = (
                sum(pr_rate_values)
                if pr_rate_values
                else (pr_volume / pr_avg_hours if pr_avg_hours else None)
            )
            common_metal_row = analyses.get(block["id"])
            daily_production_parts = []
            hourly_production_parts = []
            daily_analysis_missing = False
            hourly_analysis_missing = False
            has_hourly_flow = False
            used_analysis_dates = []
            for pr_row in pr_rows:
                volume = max(
                    float(pr_row["pr_counter_curr"] or 0)
                    - float(pr_row["pr_counter_prev_eff"] or 0),
                    0,
                )
                rate = (
                    float(pr_row["daily_pr_debit_m3h"])
                    if pr_row["daily_pr_debit_m3h"] is not None else None
                )
                effective_hours = max(
                    float(pr_row["pr_hours"] or 0)
                    - float(pr_row["pr_downtime_h"] or 0),
                    0,
                )
                if rate is None and volume > 0 and effective_hours > 0:
                    rate = volume / effective_hours
                if rate is not None:
                    has_hourly_flow = True
                analysis = effective_well_analyses.get(pr_row["well_id"])
                if analysis and analysis["metal_mg_l"] is not None:
                    value = float(analysis["metal_mg_l"])
                    used_analysis_dates.append(str(analysis["date"])[:10])
                    if volume > 0:
                        daily_production_parts.append(volume * value / 1000.0)
                    if rate is not None:
                        hourly_production_parts.append(rate * value / 1000.0)
                else:
                    if volume > 0:
                        daily_analysis_missing = True
                    if rate is not None:
                        hourly_analysis_missing = True
            daily_production = (
                None
                if daily_analysis_missing or not pr_rows
                else sum(daily_production_parts)
            )
            hourly_production = (
                None
                if hourly_analysis_missing or not has_hourly_flow
                else sum(hourly_production_parts)
            )
            if daily_production is not None and pr_volume > 0:
                metal = daily_production * 1000.0 / pr_volume
            elif (
                hourly_production is not None
                and hourly_debit is not None
                and hourly_debit > 0
            ):
                metal = hourly_production * 1000.0 / hourly_debit
            else:
                metal = (
                    float(common_metal_row["metal_mg_l"])
                    if common_metal_row and common_metal_row["metal_mg_l"] is not None
                    else None
                )
            metal_analysis_date = (
                max(used_analysis_dates)
                if used_analysis_dates
                else (common_metal_row["date"] if common_metal_row else None)
            )
            block_collectors = collectors_by_block[block["id"]]
            preliminary_acid_values = []
            has_acid_reading = False
            for collector in block_collectors:
                volume = collector["volume_m3"]
                if collector["counter_curr"] is not None:
                    has_acid_reading = True
                    if volume is None:
                        volume = max(
                            float(collector["counter_curr"])
                            - float(collector["counter_prev_eff"] or 0),
                            0,
                        )
                preliminary_acid_values.append(
                    float(volume or 0)
                    * float(collector["density_t_per_m3"] or 1.82)
                )
            preliminary_acid_t = (
                _sum(preliminary_acid_values) if has_acid_reading else None
            )
            acid_tons = (
                allocations.get(block["id"])
                if use_final_acid
                else preliminary_acid_t
            )
            hourly_acid = acid_tons / vr_avg_hours if acid_tons is not None and vr_avg_hours else None
            collector_text = self._collector_text(block_collectors, acid_tons)
            collector_values = self._collector_values(block_collectors, acid_tons)
            has_data = bool(rows)
            result.append(
                {
                    "block_id": block["id"],
                    "order": block["dashboard_order"],
                    "block_no": block["block_no"],
                    "flank": block["flank"] or "—",
                    "warehouse_id": block["acid_warehouse_id"],
                    "warehouse": block["warehouse_name"] or "—",
                    "cell": block["effective_cell"] or "—",
                    "site": block["site_name"] or "—",
                    "hourly_injectivity": hourly_injectivity,
                    "vr_regulation_m3h": well_regulations[block["id"]]["VR"],
                    "daily_injectivity": vr_volume if has_data else None,
                    "hourly_debit": hourly_debit,
                    "pr_regulation_m3h": well_regulations[block["id"]]["PR"],
                    "daily_debit": pr_volume if has_data else None,
                    "metal_mg_l": metal,
                    "metal_analysis_date": metal_analysis_date,
                    "hourly_production_kg": hourly_production,
                    "daily_production_kg": daily_production,
                    "vr_avg_hours": vr_avg_hours,
                    "pr_avg_hours": pr_avg_hours,
                    "hourly_acid_t": hourly_acid,
                    "daily_acid_t": acid_tons,
                    "collectors": collector_text,
                    **collector_values,
                    "_vr_hours_sum": sum(vr_hours_values),
                    "_vr_count": len(vr_hours_values),
                    "_pr_hours_sum": sum(pr_hours_values),
                    "_pr_count": len(pr_hours_values),
                    "_has_data": has_data,
                }
            )
        return result

    def _collector_values(
        self, collectors: list[dict], final_block_t: float | None = None
    ) -> dict[str, float | None]:
        result: dict[str, float | None] = {
            "collector_1_reg": None,
            "collector_1_calc": None,
            "collector_2_reg": None,
            "collector_2_calc": None,
        }
        preliminary = []
        for row in collectors:
            volume = row["volume_m3"]
            if volume is None and row["counter_curr"] is not None:
                volume = max(
                    float(row["counter_curr"]) - float(row["counter_prev_eff"] or 0),
                    0,
                )
            preliminary.append(
                float(volume or 0) * float(row["density_t_per_m3"] or 1.82)
            )
        preliminary_total = sum(preliminary)
        coefficient = (
            float(final_block_t) / preliminary_total
            if final_block_t is not None and preliminary_total > 0 else 0.0
        )
        for index, row in enumerate(collectors[:2], start=1):
            preliminary_t = preliminary[index - 1]
            solution_volume = float(row["solution_volume_m3"] or 0)
            result[f"collector_{index}_reg"] = (
                float(row["regulation_acidity_gpl"])
                if row["regulation_acidity_gpl"] is not None
                else None
            )
            result[f"collector_{index}_calc"] = (
                preliminary_t * coefficient * 1000.0 / solution_volume
                if solution_volume > 0
                else None
            )
        return result

    def _collector_text(
        self, collectors: list[dict], final_block_t: float | None = None
    ) -> str:
        if not collectors:
            return "—"
        preliminary = []
        for row in collectors:
            volume = row["volume_m3"]
            if volume is None and row["counter_curr"] is not None:
                volume = max(float(row["counter_curr"]) - float(row["counter_prev_eff"] or 0), 0)
            preliminary.append(
                float(volume or 0) * float(row["density_t_per_m3"] or 1.82)
            )
        total = sum(preliminary)
        coefficient = (
            float(final_block_t) / total
            if final_block_t is not None and total > 0 else 0.0
        )
        parts = []
        for index, row in enumerate(collectors):
            solution_volume = float(row["solution_volume_m3"] or 0)
            actual = (
                preliminary[index] * coefficient * 1000.0 / solution_volume
                if solution_volume > 0
                else None
            )
            regulation = row["regulation_acidity_gpl"]
            reg_text = "—" if regulation is None else f"{float(regulation):.3f}"
            actual_text = "—" if actual is None else f"{actual:.3f}"
            parts.append(f"{row['name']}: {reg_text}/{actual_text} г/л")
        return "; ".join(parts)

    def grouped_summaries(self, rows: list[dict], key: str) -> list[dict]:
        groups: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            groups[str(row.get(key) or "—")].append(row)
        return [self._aggregate(name, items) for name, items in sorted(groups.items())]

    def polygon_summary(self, rows: list[dict]) -> dict:
        return self._aggregate("Полигон", rows)

    def _aggregate(self, name: str, rows: list[dict]) -> dict:
        vr_volume = _sum(row["daily_injectivity"] for row in rows)
        pr_volume = _sum(row["daily_debit"] for row in rows)
        vr_hours_sum = _sum(row["_vr_hours_sum"] for row in rows)
        vr_count = sum(row["_vr_count"] for row in rows)
        pr_hours_sum = _sum(row["_pr_hours_sum"] for row in rows)
        pr_count = sum(row["_pr_count"] for row in rows)
        vr_avg = vr_hours_sum / vr_count if vr_count else None
        pr_avg = pr_hours_sum / pr_count if pr_count else None
        daily_acid_values = [row["daily_acid_t"] for row in rows if row["daily_acid_t"] is not None]
        daily_acid = _sum(daily_acid_values) if daily_acid_values else None
        production_values = [row["daily_production_kg"] for row in rows if row["daily_production_kg"] is not None]
        daily_production = _sum(production_values) if production_values else None
        hourly_production_values = [
            row["hourly_production_kg"]
            for row in rows if row["hourly_production_kg"] is not None
        ]
        hourly_production = (
            _sum(hourly_production_values) if hourly_production_values else None
        )
        metal = (
            daily_production * 1000.0 / pr_volume
            if daily_production is not None and pr_volume else None
        )
        has_data = any(row["_has_data"] for row in rows)
        hourly_injectivity_values = [
            row["hourly_injectivity"]
            for row in rows
            if row["hourly_injectivity"] is not None
        ]
        hourly_debit_values = [
            row["hourly_debit"]
            for row in rows
            if row["hourly_debit"] is not None
        ]
        return {
            "name": name,
            "hourly_injectivity": _sum(hourly_injectivity_values) if hourly_injectivity_values else None,
            "daily_injectivity": vr_volume if has_data else None,
            "hourly_debit": _sum(hourly_debit_values) if hourly_debit_values else None,
            "daily_debit": pr_volume if has_data else None,
            "metal_mg_l": metal,
            "hourly_production_kg": hourly_production,
            "daily_production_kg": daily_production,
            "vr_avg_hours": vr_avg,
            "pr_avg_hours": pr_avg,
            "hourly_acid_t": daily_acid / vr_avg if daily_acid is not None and vr_avg else None,
            "daily_acid_t": daily_acid,
            "collectors": "—",
        }

    def warehouse_summaries(self, day: str) -> list[dict]:
        from core.services.acid import AcidService

        acid_service = AcidService(self.db)
        preliminary_rows = acid_service.get_preliminary_acid_by_block(day)
        control_by_warehouse = {
            row["warehouse_id"]: row
            for row in acid_service.warehouse_control_sheet(day)
        }
        preliminary_by_warehouse: dict[int | None, float] = defaultdict(float)
        meter_rows_by_warehouse: dict[int | None, int] = defaultdict(int)
        for row in preliminary_rows:
            preliminary_by_warehouse[row["warehouse_id"]] += row["preliminary_t"]
            meter_rows_by_warehouse[row["warehouse_id"]] += row["readings_count"]
        with self.db.connect() as con:
            warehouses = list(
                con.execute(
                    "SELECT id, name FROM acid_warehouses WHERE status='active' ORDER BY name"
                )
            )
            tanks = list(
                con.execute(
                    "SELECT id, name, warehouse_id FROM acid_tanks WHERE is_active=1"
                )
            )
            levels = {
                row["tank_id"]: row
                for row in con.execute("SELECT * FROM acid_levels WHERE date=?", (day,))
            }
            previous_ends = {
                row["tank_id"]: row["previous_end_t"]
                for row in con.execute(
                    """
                    SELECT at.id AS tank_id,
                           (SELECT al.level_end_t
                            FROM acid_levels al
                            WHERE al.tank_id=at.id AND al.date<?
                              AND al.level_end_t IS NOT NULL
                            ORDER BY al.date DESC, al.id DESC LIMIT 1
                           ) AS previous_end_t
                    FROM acid_tanks at WHERE at.is_active=1
                    """,
                    (day,),
                )
            }
            deliveries = list(
                con.execute(
                    "SELECT * FROM acid_truck_deliveries WHERE date=? ORDER BY id",
                    (day,),
                )
            )
        warehouse_names = {row["id"]: row["name"] for row in warehouses}
        if any(tank["warehouse_id"] is None for tank in tanks):
            warehouse_names[None] = "Без привязки к складу"
        result = []
        for warehouse_id, name in warehouse_names.items():
            group_tanks = [tank for tank in tanks if tank["warehouse_id"] == warehouse_id]
            tank_ids = {tank["id"] for tank in group_tanks}
            group_deliveries = [
                row for row in deliveries if row["warehouse_id"] == warehouse_id
            ]
            begin_values = []
            for tank_id in tank_ids:
                current = levels.get(tank_id)
                value = (
                    current["level_begin_t"]
                    if current and current["level_begin_t"] is not None
                    else previous_ends.get(tank_id)
                )
                if value is not None:
                    begin_values.append(value)
            end_values = [
                levels[tank_id]["level_end_t"]
                for tank_id in tank_ids
                if tank_id in levels and levels[tank_id]["level_end_t"] is not None
            ]
            levels_complete = bool(tank_ids) and len(end_values) == len(tank_ids)
            receipts = _sum(row["mass_t"] for row in group_deliveries)
            consumption = receipts
            for tank_id in tank_ids:
                level = levels.get(tank_id)
                if not level:
                    continue
                consumption += (
                    float(level["level_begin_t"] or 0)
                    + float(level["transfers_in_t"] or 0)
                    - float(level["transfers_out_t"] or 0)
                    + float(level["adjustments_t"] or 0)
                    - float(level["level_end_t"] or 0)
                )
            control = control_by_warehouse.get(warehouse_id, {})
            cppr = control.get("cppr_consumption_t")
            polygon = (
                consumption - float(cppr or 0.0)
                if levels_complete and cppr is not None
                else (
                    preliminary_by_warehouse[warehouse_id]
                    if meter_rows_by_warehouse[warehouse_id] > 0
                    else None
                )
            )
            estimated_total = (
                consumption
                if levels_complete
                else (
                    polygon + float(cppr or 0.0)
                    if polygon is not None and cppr is not None
                    else polygon
                )
            )
            result.append(
                {
                    "warehouse_id": warehouse_id,
                    "name": name,
                    "previous_balance_t": _sum(begin_values) if begin_values else None,
                    "receipts_t": receipts if group_deliveries else (0.0 if begin_values else None),
                    "current_balance_t": _sum(end_values) if levels_complete else None,
                    "consumption_t": estimated_total,
                    "cppr_consumption_t": cppr,
                    "polygon_consumption_t": polygon,
                    "q_total_consumption_t": control.get("q_total_consumption_t"),
                    "q_total_delta_t": (
                        (
                            float(control["q_total_consumption_t"]) - polygon
                        )
                        if control.get("q_total_consumption_t") is not None
                        and polygon is not None
                        else None
                    ),
                    "truck_count": len(group_deliveries),
                    "tank_count": len(group_tanks),
                }
            )
        return result

    def move_block(self, block_id: int, direction: int) -> None:
        if direction not in (-1, 1):
            raise ValueError("direction must be -1 or 1")
        with self.db.connect() as con:
            rows = list(
                con.execute(
                    "SELECT id FROM blocks ORDER BY dashboard_order, block_no"
                )
            )
            ids = [row["id"] for row in rows]
            if block_id not in ids:
                return
            index = ids.index(block_id)
            target = index + direction
            if target < 0 or target >= len(ids):
                return
            ids[index], ids[target] = ids[target], ids[index]
            for order, item_id in enumerate(ids, start=1):
                con.execute(
                    "UPDATE blocks SET dashboard_order=? WHERE id=?", (order, item_id)
                )

    def dashboard_order_rows(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT id,block_no,COALESCE(dashboard_hidden,0) AS hidden
                FROM blocks
                WHERE COALESCE(status,'active')='active'
                ORDER BY dashboard_order,block_no
                """
            ))

    def save_dashboard_order(self, block_ids: list[int]) -> None:
        if len(block_ids) != len(set(block_ids)):
            raise ValueError("Блок указан в порядке дважды")
        with self.db.connect() as con:
            valid = {
                int(row["id"]) for row in con.execute(
                    """
                    SELECT id FROM blocks
                    WHERE COALESCE(status,'active')='active'
                    """
                )
            }
            if set(block_ids) != valid:
                raise ValueError("Состав блоков изменился. Откройте настройку заново")
            for order, block_id in enumerate(block_ids, start=1):
                con.execute(
                    "UPDATE blocks SET dashboard_order=? WHERE id=?",
                    (order, block_id),
                )

    def set_block_hidden(self, block_id: int, hidden: bool) -> None:
        with self.db.connect() as con:
            con.execute(
                "UPDATE blocks SET dashboard_hidden=? WHERE id=?",
                (1 if hidden else 0, block_id),
            )

    def hidden_blocks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(
                con.execute(
                    """
                    SELECT id, block_no FROM blocks
                    WHERE COALESCE(dashboard_hidden,0)=1
                    ORDER BY dashboard_order, block_no
                    """
                )
            )

    def show_all_blocks(self) -> None:
        with self.db.connect() as con:
            con.execute("UPDATE blocks SET dashboard_hidden=0")
