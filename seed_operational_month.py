from __future__ import annotations

import argparse
import math
import random
import sqlite3
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from core.db.migrate import DB_PATH, run_all


SEED = 20260719
BLOCK_COUNT = 28
DAYS = 30
DENSITY_T_M3 = 1.82
TANK_VOLUME_M3 = 300.0
TANK_CAPACITY_T = TANK_VOLUME_M3 * DENSITY_T_M3


def table_exists(con: sqlite3.Connection, name: str) -> bool:
    return con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def clear_operational_data(con: sqlite3.Connection) -> None:
    tables = [
        "audit_log",
        "acid_day_status",
        "acid_truck_deliveries",
        "acid_distribution",
        "acid_levels",
        "acid_deliveries",
        "acid_consumption",
        "daily_summaries",
        "acid_pipeline_readings",
        "well_pipeline_connections",
        "acid_pipelines",
        "vr_pipelines",
        "block_acidity_analyses",
        "metal_analyses",
        "acid_analyses",
        "block_analyses",
        "repair_works",
        "downtimes",
        "rvr_events",
        "daily_readings",
        "well_mode_history",
        "block_mode_history",
        "wells",
        "blocks",
        "tank_calibration",
        "acid_tanks",
        "acid_warehouses",
        "vl_cells",
        "production_sites",
    ]
    for table in tables:
        if table_exists(con, table):
            con.execute(f'DELETE FROM "{table}"')
    if table_exists(con, "sqlite_sequence"):
        placeholders = ",".join("?" for _ in tables)
        con.execute(
            f"DELETE FROM sqlite_sequence WHERE name IN ({placeholders})", tables
        )


def minute_text(value: int) -> str:
    return f"{value // 60:02d}:{value % 60:02d}"


def elapsed_hours(previous: int, current: int) -> float:
    return 24.0 + (current - previous) / 60.0


def effective_hours(rng: random.Random, elapsed: float) -> float:
    unavoidable = max(elapsed - 24.0, 0.0)
    downtime = unavoidable + rng.uniform(0.25, 1.75)
    return round(min(23.75, max(19.0, elapsed - downtime)), 3)


def split_truck_loads(
    rng: random.Random, total_t: float, truck_count: int
) -> list[float]:
    remaining = round(total_t, 3)
    loads: list[float] = []
    for index in range(truck_count):
        left = truck_count - index - 1
        if left == 0:
            value = remaining
        else:
            low = max(35.0, remaining - 43.0 * left)
            high = min(43.0, remaining - 35.0 * left)
            value = rng.uniform(low, high)
        value = round(value, 3)
        loads.append(value)
        remaining = round(remaining - value, 3)
    loads[-1] = round(loads[-1] + remaining, 3)
    return loads


def choose_truck_count(total_t: float) -> int:
    candidates = [
        n
        for n in range(1, 80)
        if 35.0 * n <= total_t + 1e-6 <= 43.0 * n
    ]
    if not candidates:
        raise ValueError(f"Cannot split {total_t:.3f} t into 35-43 t trucks")
    return min(candidates, key=lambda n: abs(total_t / n - 39.0))


def insert_master_data(
    con: sqlite3.Connection, rng: random.Random, start_day: date
) -> tuple[list[dict], dict[int, list[int]]]:
    cells: list[int] = []
    for number in (1, 2):
        cells.append(con.execute(
            "INSERT INTO vl_cells(name, sort_order) VALUES (?, ?)",
            (f"Ячейка ВЛ-{number}", number),
        ).lastrowid)
    sites = [
        con.execute(
            "INSERT INTO production_sites(name, sort_order) VALUES (?, ?)",
            (f"Участок-{number}", number),
        ).lastrowid
        for number in range(1, 6)
    ]
    warehouses: list[int] = []
    tanks_by_warehouse: dict[int, list[int]] = {}
    for number in (1, 2):
        warehouse_id = con.execute(
            """
            INSERT INTO acid_warehouses(name, location, capacity_m3, status)
            VALUES (?, ?, ?, 'active')
            """,
            (f"ССК-{number}", f"Площадка серной кислоты {number}", 600.0),
        ).lastrowid
        warehouses.append(warehouse_id)
        tanks_by_warehouse[warehouse_id] = []
        for tank_number in (1, 2):
            tank_id = con.execute(
                """
                INSERT INTO acid_tanks(
                    name, capacity_t, capacity_m3, location, height_cm,
                    is_active, warehouse_id
                ) VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    f"ССК-{number}-Е{tank_number}",
                    TANK_CAPACITY_T,
                    300.0,
                    f"ССК-{number}; объём 300 м³; плотность 1,82 т/м³",
                    600,
                    warehouse_id,
                ),
            ).lastrowid
            tanks_by_warehouse[warehouse_id].append(tank_id)
            con.executemany(
                """
                INSERT INTO tank_calibration(tank_id, cm, tons, volume_m3)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        tank_id,
                        cm,
                        round((300.0 * cm / 600.0) * DENSITY_T_M3, 6),
                        round(300.0 * cm / 600.0, 6),
                    )
                    for cm in range(601)
                ],
            )

    raw_metals = [rng.uniform(172.0, 218.0) for _ in range(BLOCK_COUNT)]
    metal_shift = 195.0 - sum(raw_metals) / len(raw_metals)
    blocks: list[dict] = []
    for number in range(1, BLOCK_COUNT + 1):
        warehouse_id = warehouses[(number - 1) % 2]
        flank = f"Фланг-{1 + ((number - 1) // 7) % 2}"
        vl = ""
        cell = f"Ячейка ВЛ-{1 + ((number - 1) % 2)}"
        vl_cell_id = cells[(number - 1) % 2]
        site_id = sites[(number - 1) % 5]
        block_id = con.execute(
            """
            INSERT INTO blocks(
                block_no, flank, vl, cell, area_m2, horizon_power, ore_mass_t,
                regime, vr_pipelines_count, acid_pipelines_count, grm_power,
                reserves_volume, status, dashboard_order, acid_warehouse_id,
                updated_at, vl_cell_id, site_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 2, 2, ?, ?, 'active', ?, ?, ?, ?, ?)
            """,
            (
                f"Блок-{number:02d}",
                flank,
                vl,
                cell,
                round(rng.uniform(35_000, 85_000), 1),
                round(rng.uniform(6.0, 14.0), 2),
                round(rng.uniform(500_000, 1_500_000), 1),
                "рабочий",
                round(rng.uniform(4.0, 8.0), 2),
                round(rng.uniform(250_000, 900_000), 1),
                number,
                warehouse_id,
                datetime.now().isoformat(timespec="seconds"),
                vl_cell_id,
                site_id,
            ),
        ).lastrowid
        con.execute(
            "INSERT INTO block_mode_history(block_id, mode, date_from, note) VALUES (?, 'active', ?, ?)",
            (block_id, (start_day - timedelta(days=1)).isoformat(), "Начальный режим"),
        )

        vr_pipelines: list[int] = []
        acid_pipelines: list[dict] = []
        for pipeline_no in (1, 2):
            vr_id = con.execute(
                "INSERT INTO vr_pipelines(block_id, pipeline_no, name) VALUES (?, ?, ?)",
                (block_id, pipeline_no, f"ВР-{pipeline_no}"),
            ).lastrowid
            low, high = ((5.0, 10.0) if pipeline_no == 1 else (15.0, 20.0))
            regulation = round(rng.uniform(low, high), 3)
            acid_id = con.execute(
                """
                INSERT INTO acid_pipelines(
                    block_id, pipeline_no, vr_pipeline_id, name, is_active,
                    regulation_acidity_gpl
                ) VALUES (?, ?, ?, ?, 1, ?)
                """,
                (block_id, pipeline_no, vr_id, f"К-{pipeline_no}", regulation),
            ).lastrowid
            vr_pipelines.append(vr_id)
            acid_pipelines.append(
                {
                    "id": acid_id,
                    "vr_id": vr_id,
                    "no": pipeline_no,
                    "reg": regulation,
                    "low": low,
                    "high": high,
                }
            )
            con.execute(
                """
                INSERT INTO block_acidity_analyses(
                    date, block_id, metric_name, value, sample_no, lab_name, note
                ) VALUES (?, ?, ?, ?, ?, 'Лаборатория полигона', ?)
                """,
                (
                    start_day.isoformat(),
                    block_id,
                    f"К-{pipeline_no} регламентная кислотность, г/л",
                    regulation,
                    f"AC-{number:02d}-{pipeline_no}",
                    "Регламентная кислотность коллектора",
                ),
            )

        wells: list[dict] = []
        vr_count = rng.randint(30, 40)
        pr_count = rng.randint(12, 15)
        for well_number in range(1, vr_count + 1):
            pipeline_index = (well_number - 1) % 2
            well_id = con.execute(
                """
                INSERT INTO wells(
                    block_id, well_no, type, current_mode, depth_m, filter_type,
                    status
                ) VALUES (?, ?, 'VR', 'VR', ?, 'перфорированный', 'active')
                """,
                (
                    block_id,
                    f"Б{number:02d}-ВР-{well_number:03d}",
                    round(rng.uniform(120.0, 260.0), 1),
                ),
            ).lastrowid
            con.execute(
                """
                INSERT INTO well_pipeline_connections(
                    well_id, vr_pipeline_id, acid_pipeline_id, connection_date,
                    mode, note
                ) VALUES (?, ?, ?, ?, 'VR+ACID', ?)
                """,
                (
                    well_id,
                    vr_pipelines[pipeline_index],
                    acid_pipelines[pipeline_index]["id"],
                    (start_day - timedelta(days=1)).isoformat(),
                    f"Подключена к ВР-{pipeline_index + 1}",
                ),
            )
            con.execute(
                "INSERT INTO well_mode_history(well_id, mode, date_from) VALUES (?, 'VR', ?)",
                (well_id, (start_day - timedelta(days=1)).isoformat()),
            )
            wells.append(
                {
                    "id": well_id,
                    "mode": "VR",
                    "vr_id": vr_pipelines[pipeline_index],
                    "base_rate": rng.uniform(3.1, 4.9),
                }
            )
        for well_number in range(1, pr_count + 1):
            well_id = con.execute(
                """
                INSERT INTO wells(
                    block_id, well_no, type, current_mode, depth_m, filter_type,
                    status
                ) VALUES (?, ?, 'PR', 'PR', ?, 'щелевой', 'active')
                """,
                (
                    block_id,
                    f"Б{number:02d}-ПР-{well_number:03d}",
                    round(rng.uniform(140.0, 280.0), 1),
                ),
            ).lastrowid
            con.execute(
                """
                INSERT INTO well_pipeline_connections(
                    well_id, connection_date, mode, note
                ) VALUES (?, ?, 'PR', 'Откачная скважина')
                """,
                (well_id, (start_day - timedelta(days=1)).isoformat()),
            )
            con.execute(
                "INSERT INTO well_mode_history(well_id, mode, date_from) VALUES (?, 'PR', ?)",
                (well_id, (start_day - timedelta(days=1)).isoformat()),
            )
            wells.append(
                {
                    "id": well_id,
                    "mode": "PR",
                    "vr_id": None,
                    "base_rate": rng.uniform(6.1, 7.9),
                }
            )

        metal = round(raw_metals[number - 1] + metal_shift, 3)
        blocks.append(
            {
                "id": block_id,
                "number": number,
                "warehouse_id": warehouse_id,
                "wells": wells,
                "acid_pipelines": acid_pipelines,
                "metal": metal,
            }
        )
    return blocks, tanks_by_warehouse


def insert_month(
    con: sqlite3.Connection,
    rng: random.Random,
    blocks: list[dict],
    tanks_by_warehouse: dict[int, list[int]],
    start_day: date,
    end_day: date,
) -> None:
    all_days = [start_day + timedelta(days=i) for i in range(DAYS)]
    reading_minutes: dict[int, dict[date, int]] = {}
    for block in blocks:
        reading_minutes[block["id"]] = {
            day: rng.randint(20 * 60, 22 * 60) for day in [start_day - timedelta(days=1), *all_days]
        }

    pr_counters = {
        well["id"]: 0.0
        for block in blocks
        for well in block["wells"]
        if well["mode"] == "PR"
    }
    acid_counters = {
        pipeline["id"]: 0.0
        for block in blocks
        for pipeline in block["acid_pipelines"]
    }
    tank_states = {
        tank_id: round(rng.uniform(330.0, 380.0), 3)
        for tank_ids in tanks_by_warehouse.values()
        for tank_id in tank_ids
    }
    truck_serial = 1

    for day_index, day in enumerate(all_days):
        day_text = day.isoformat()
        previous_day = day - timedelta(days=1)
        block_acid: dict[int, float] = {}
        block_vr_total: dict[int, float] = {}
        total_pr = 0.0
        total_vr = 0.0

        for block in blocks:
            current_minute = reading_minutes[block["id"]][day]
            previous_minute = reading_minutes[block["id"]][previous_day]
            elapsed = elapsed_hours(previous_minute, current_minute)
            vr_by_pipeline: dict[int, float] = defaultdict(float)
            vr_hours_by_pipeline: dict[int, list[float]] = defaultdict(list)

            for well in block["wells"]:
                worked = effective_hours(rng, elapsed)
                rate = min(
                    8.0 if well["mode"] == "PR" else 5.0,
                    max(
                        6.0 if well["mode"] == "PR" else 3.0,
                        well["base_rate"] + rng.uniform(-0.12, 0.12),
                    ),
                )
                volume = round(rate * worked, 3)
                common = (
                    day_text,
                    block["id"],
                    well["id"],
                    minute_text(current_minute),
                    minute_text(previous_minute),
                )
                if well["mode"] == "PR":
                    previous_counter = pr_counters[well["id"]]
                    current_counter = round(previous_counter + volume, 3)
                    pr_counters[well["id"]] = current_counter
                    con.execute(
                        """
                        INSERT INTO daily_readings(
                            date, block_id, well_id, reading_time,
                            reading_time_prev, pr_counter_prev_eff,
                            pr_counter_curr, pr_hours, pr_downtime_h,
                            vr_volume_m3, vr_hours, vr_downtime_h,
                            daily_pr_debit_m3h, status, created_by,
                            validated_by, validated_at, approved_by, approved_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 24, ?, 0, 0, 0, ?,
                                  'approved', 'dispatcher', 'dispatcher', ?,
                                  'technologist', ?)
                        """,
                        (
                            *common,
                            previous_counter,
                            current_counter,
                            round(24.0 - worked, 3),
                            round((current_counter - previous_counter) / worked, 3),
                            f"{day_text} 22:30:00",
                            f"{day_text} 23:00:00",
                        ),
                    )
                    total_pr += current_counter - previous_counter
                else:
                    con.execute(
                        """
                        INSERT INTO daily_readings(
                            date, block_id, well_id, reading_time,
                            reading_time_prev, pr_counter_prev_eff,
                            pr_counter_curr, pr_hours, pr_downtime_h,
                            vr_volume_m3, vr_hours, vr_downtime_h,
                            daily_vr_injectivity_m3h, status, created_by,
                            validated_by, validated_at, approved_by, approved_at
                        ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, 0, ?, 24, ?, ?,
                                  'approved', 'dispatcher', 'dispatcher', ?,
                                  'technologist', ?)
                        """,
                        (
                            *common,
                            volume,
                            round(24.0 - worked, 3),
                            round(volume / worked, 3),
                            f"{day_text} 22:30:00",
                            f"{day_text} 23:00:00",
                        ),
                    )
                    vr_by_pipeline[well["vr_id"]] += volume
                    vr_hours_by_pipeline[well["vr_id"]].append(worked)
                    total_vr += volume

            block_vr_total[block["id"]] = sum(vr_by_pipeline.values())
            acid_tons = 0.0
            for pipeline in block["acid_pipelines"]:
                solution_volume = vr_by_pipeline[pipeline["vr_id"]]
                actual_acidity = min(
                    pipeline["high"],
                    max(pipeline["low"], pipeline["reg"] + rng.uniform(-0.45, 0.45)),
                )
                mass_t = actual_acidity * solution_volume / 1000.0
                acid_volume_m3 = mass_t / DENSITY_T_M3
                previous_counter = acid_counters[pipeline["id"]]
                current_counter = round(previous_counter + acid_volume_m3, 3)
                acid_counters[pipeline["id"]] = current_counter
                measured_volume = current_counter - previous_counter
                measured_mass = measured_volume * DENSITY_T_M3
                average_hours = sum(vr_hours_by_pipeline[pipeline["vr_id"]]) / len(
                    vr_hours_by_pipeline[pipeline["vr_id"]]
                )
                con.execute(
                    """
                    INSERT INTO acid_pipeline_readings(
                        date, acid_pipeline_id, counter_prev_eff, counter_curr,
                        volume_m3, hours, downtime_h, note, reading_time,
                        reading_time_prev, density_t_per_m3
                    ) VALUES (?, ?, ?, ?, ?, 24, ?, ?, ?, ?, ?)
                    """,
                    (
                        day_text,
                        pipeline["id"],
                        previous_counter,
                        current_counter,
                        measured_volume,
                        round(24.0 - average_hours, 3),
                        f"Расчётная кислотность {actual_acidity:.3f} г/л",
                        minute_text(current_minute),
                        minute_text(previous_minute),
                        DENSITY_T_M3,
                    ),
                )
                acid_tons += measured_mass
            block_acid[block["id"]] = round(acid_tons, 3)

            if day_index % 7 == 0 or day == end_day:
                metal = round(block["metal"] + rng.uniform(-4.0, 4.0), 3)
                con.execute(
                    """
                    INSERT INTO metal_analyses(
                        date, block_id, well_id, metal_mg_l, sample_no, lab_name, note
                    ) VALUES (?, ?, NULL, ?, ?, 'Лаборатория полигона', ?)
                    """,
                    (
                        day_text,
                        block["id"],
                        metal,
                        f"MET-{day:%m%d}-{block['number']:02d}",
                        "Единица измерения: мг/л",
                    ),
                )

        warehouse_consumption: dict[int, float] = defaultdict(float)
        for block in blocks:
            warehouse_consumption[block["warehouse_id"]] += block_acid[block["id"]]
            con.execute(
                """
                INSERT INTO acid_distribution(date, block_id, acid_tons, method, note)
                VALUES (?, ?, ?, 'по счётчикам', ?)
                """,
                (
                    day_text,
                    block["id"],
                    block_acid[block["id"]],
                    "Расход после сверки с уровнями ССК",
                ),
            )

        daily_receipts = 0.0
        for warehouse_id, tank_ids in tanks_by_warehouse.items():
            con.execute(
                """
                INSERT INTO acid_warehouse_density(
                    date, warehouse_id, density_kg_m3, reading_time
                ) VALUES (?, ?, ?, '00:00')
                """,
                (day_text, warehouse_id, DENSITY_T_M3 * 1000.0),
            )
            consumption = round(warehouse_consumption[warehouse_id], 3)
            begin_total = sum(tank_states[tank_id] for tank_id in tank_ids)
            target_end_total = min(760.0, max(660.0, 710.0 + rng.uniform(-25.0, 25.0)))
            receipt_target = round(consumption + target_end_total - begin_total, 3)
            truck_count = choose_truck_count(receipt_target)
            loads = split_truck_loads(rng, receipt_target, truck_count)
            receipts_by_tank = {tank_id: 0.0 for tank_id in tank_ids}
            for load in loads:
                tank_id = min(
                    tank_ids,
                    key=lambda item: tank_states[item] + receipts_by_tank[item],
                )
                receipts_by_tank[tank_id] = round(receipts_by_tank[tank_id] + load, 3)
                arrival_minute = rng.randint(6 * 60, 19 * 60)
                con.execute(
                    """
                    INSERT INTO acid_truck_deliveries(
                        date, vehicle_plate, ttn_number, mass_t, warehouse_id,
                        note, created_by
                    ) VALUES (?, ?, ?, ?, ?, ?, 'dispatcher')
                    """,
                    (
                        day_text,
                        f"А{truck_serial:03d}СК96",
                        f"ТТН-{day:%Y%m%d}-{truck_serial:04d}",
                        round(load, 3),
                        warehouse_id,
                        "Серная кислота; учёт в тоннах",
                    ),
                )
                truck_serial += 1
                daily_receipts += load

            available = {
                tank_id: tank_states[tank_id] + receipts_by_tank[tank_id]
                for tank_id in tank_ids
            }
            first_end = min(
                TANK_CAPACITY_T - 20.0,
                max(120.0, target_end_total / 2.0 + rng.uniform(-8.0, 8.0)),
            )
            second_end = target_end_total - first_end
            ends = {tank_ids[0]: first_end, tank_ids[1]: second_end}
            for tank_id in tank_ids:
                if ends[tank_id] >= available[tank_id]:
                    raise ValueError("Tank allocation produced negative consumption")
                begin = tank_states[tank_id]
                end = round(ends[tank_id], 3)
                receipts = receipts_by_tank[tank_id]
                con.execute(
                    """
                    INSERT INTO acid_tank_density(
                        date, tank_id, density_kg_m3, reading_time
                    ) VALUES (?, ?, ?, '00:00')
                    """,
                    (day_text, tank_id, DENSITY_T_M3 * 1000.0),
                )
                con.execute(
                    """
                    INSERT INTO acid_levels(
                        date, tank_id, level_begin_t, level_end_t, receipts_t,
                        transfers_in_t, transfers_out_t, adjustments_t, note,
                        level_begin_cm, level_end_cm, level_begin_m3, level_end_m3,
                        density_t_per_m3, reading_time
                    ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?, ?, ?, ?, '00:00')
                    """,
                    (
                        day_text,
                        tank_id,
                        begin,
                        end,
                        0,
                        "Плотность 1,82 т/м³; вместимость 300 м³ (546 т)",
                        round(begin / DENSITY_T_M3 * 2),
                        round(end / DENSITY_T_M3 * 2),
                        round(begin / DENSITY_T_M3, 6),
                        round(end / DENSITY_T_M3, 6),
                        DENSITY_T_M3,
                    ),
                )
                tank_states[tank_id] = end

        allocated = round(sum(block_acid.values()), 3)
        warehouse_total = round(sum(warehouse_consumption.values()), 3)
        con.execute(
            """
            INSERT INTO acid_day_status(
                date, warehouse_consumption_t, allocated_t, delta_t, status,
                calculated_at, reconciled_at, approved_at, updated_at
            ) VALUES (?, ?, ?, ?, 'approved', ?, ?, ?, ?)
            """,
            (
                day_text,
                warehouse_total,
                allocated,
                round(warehouse_total - allocated, 3),
                f"{day_text} 22:35:00",
                f"{day_text} 22:40:00",
                f"{day_text} 23:00:00",
                f"{day_text} 23:00:00",
            ),
        )
        con.execute(
            """
            INSERT INTO daily_summaries(
                date, total_vr_volume_m3, total_pr_volume_m3,
                total_acid_consumption_m3, status, created_by, validated_by,
                validated_at, approved_by, approved_at, technologist_comment,
                total_acid_consumption_tons
            ) VALUES (?, ?, ?, ?, 'approved', 'dispatcher', 'dispatcher', ?,
                      'technologist', ?, 'Данные проверены и закрыты', ?)
            """,
            (
                day_text,
                round(total_vr, 3),
                round(total_pr, 3),
                round(warehouse_total / DENSITY_T_M3, 3),
                f"{day_text} 22:40:00",
                f"{day_text} 23:00:00",
                warehouse_total,
            ),
        )


def verify(con: sqlite3.Connection, today: date) -> list[str]:
    errors: list[str] = []

    def scalar(sql: str, params: tuple = ()):
        return con.execute(sql, params).fetchone()[0]

    if scalar("SELECT COUNT(*) FROM blocks") != BLOCK_COUNT:
        errors.append("Expected 28 blocks")
    if scalar("SELECT COUNT(*) FROM acid_warehouses") != 2:
        errors.append("Expected 2 acid warehouses")
    if scalar("SELECT COUNT(*) FROM acid_tanks") != 4:
        errors.append("Expected 4 acid tanks")
    if scalar("SELECT COUNT(*) FROM production_sites WHERE status='active'") != 5:
        errors.append("Expected 5 production sites")
    if scalar("SELECT COUNT(*) FROM vl_cells WHERE status='active'") != 2:
        errors.append("Expected 2 active VL cells")
    if scalar("SELECT COUNT(DISTINCT date) FROM daily_summaries") != DAYS:
        errors.append("Expected 30 historical days")
    for table in (
        "daily_readings",
        "acid_pipeline_readings",
        "acid_levels",
        "acid_truck_deliveries",
        "acid_distribution",
        "daily_summaries",
        "acid_day_status",
    ):
        if scalar(f"SELECT COUNT(*) FROM {table} WHERE date=?", (today.isoformat(),)):
            errors.append(f"Current day is not empty in {table}")

    bad_blocks = scalar(
        """
        SELECT COUNT(*) FROM blocks b
        WHERE b.acid_warehouse_id IS NULL OR b.vl_cell_id IS NULL OR b.site_id IS NULL
           OR b.flank='' OR b.cell=''
           OR (SELECT COUNT(*) FROM vr_pipelines vp WHERE vp.block_id=b.id)<>2
           OR (SELECT COUNT(*) FROM acid_pipelines ap WHERE ap.block_id=b.id)<>2
        """
    )
    if bad_blocks:
        errors.append(f"Invalid block links: {bad_blocks}")
    bad_well_counts = scalar(
        """
        SELECT COUNT(*) FROM (
          SELECT b.id,
                 SUM(CASE WHEN w.type='VR' THEN 1 ELSE 0 END) vr_count,
                 SUM(CASE WHEN w.type='PR' THEN 1 ELSE 0 END) pr_count
          FROM blocks b JOIN wells w ON w.block_id=b.id GROUP BY b.id
        ) x WHERE vr_count NOT BETWEEN 30 AND 40 OR pr_count NOT BETWEEN 12 AND 15
        """
    )
    if bad_well_counts:
        errors.append(f"Invalid well counts: {bad_well_counts}")
    bad_connections = scalar(
        """
        SELECT COUNT(*) FROM wells w
        LEFT JOIN well_pipeline_connections c
          ON c.well_id=w.id AND c.disconnection_date IS NULL
        WHERE (w.type='VR' AND (c.vr_pipeline_id IS NULL OR c.acid_pipeline_id IS NULL))
           OR c.id IS NULL
        """
    )
    if bad_connections:
        errors.append(f"Invalid well connections: {bad_connections}")

    initial_pr = scalar(
        """
        SELECT COUNT(*) FROM daily_readings d
        WHERE d.date=(SELECT MIN(date) FROM daily_readings)
          AND d.pr_counter_prev_eff<>0
        """
    )
    initial_acid = scalar(
        """
        SELECT COUNT(*) FROM acid_pipeline_readings d
        WHERE d.date=(SELECT MIN(date) FROM acid_pipeline_readings)
          AND d.counter_prev_eff<>0
        """
    )
    if initial_pr or initial_acid:
        errors.append("Initial counters are not zero")
    pr_breaks = scalar(
        """
        SELECT COUNT(*) FROM (
          SELECT well_id, date, pr_counter_prev_eff,
                 LAG(pr_counter_curr) OVER (PARTITION BY well_id ORDER BY date) prior
          FROM daily_readings WHERE pr_counter_curr>0
        ) WHERE prior IS NOT NULL AND ABS(pr_counter_prev_eff-prior)>0.001
        """
    )
    acid_breaks = scalar(
        """
        SELECT COUNT(*) FROM (
          SELECT acid_pipeline_id, date, counter_prev_eff,
                 LAG(counter_curr) OVER (PARTITION BY acid_pipeline_id ORDER BY date) prior
          FROM acid_pipeline_readings
        ) WHERE prior IS NOT NULL AND ABS(counter_prev_eff-prior)>0.001
        """
    )
    if pr_breaks or acid_breaks:
        errors.append(f"Counter continuity errors: PR={pr_breaks}, acid={acid_breaks}")

    bad_pr_rates = scalar(
        """
        SELECT COUNT(*) FROM daily_readings
        WHERE pr_counter_curr>0 AND
          (pr_counter_curr-pr_counter_prev_eff)/(pr_hours-pr_downtime_h)
          NOT BETWEEN 5.999 AND 8.001
        """
    )
    bad_vr_rates = scalar(
        """
        SELECT COUNT(*) FROM daily_readings
        WHERE vr_volume_m3>0 AND vr_volume_m3/(vr_hours-vr_downtime_h)
          NOT BETWEEN 2.999 AND 5.001
        """
    )
    if bad_pr_rates or bad_vr_rates:
        errors.append(f"Rate errors: PR={bad_pr_rates}, VR={bad_vr_rates}")
    bad_times = scalar(
        """
        SELECT COUNT(*) FROM daily_readings
        WHERE reading_time<'20:00' OR reading_time>'22:00'
           OR reading_time_prev<'20:00' OR reading_time_prev>'22:00'
        """
    )
    if bad_times:
        errors.append(f"Reading time errors: {bad_times}")

    bad_trucks = scalar(
        "SELECT COUNT(*) FROM acid_truck_deliveries WHERE mass_t NOT BETWEEN 35 AND 43"
    )
    bad_levels = scalar(
        """
        SELECT COUNT(*) FROM acid_levels al JOIN acid_tanks t ON t.id=al.tank_id
        WHERE al.level_begin_t<=0 OR al.level_end_t<=0
           OR al.level_begin_t>t.capacity_t OR al.level_end_t>t.capacity_t
        """
    )
    level_breaks = scalar(
        """
        SELECT COUNT(*) FROM (
          SELECT tank_id, date, level_begin_t,
                 LAG(level_end_t) OVER (PARTITION BY tank_id ORDER BY date) prior
          FROM acid_levels
        ) WHERE prior IS NOT NULL AND ABS(level_begin_t-prior)>0.001
        """
    )
    balance_errors = scalar(
        """
        WITH trucks AS (
          SELECT date,warehouse_id,SUM(mass_t) receipts
          FROM acid_truck_deliveries GROUP BY date,warehouse_id
        ), levels AS (
          SELECT al.date,t.warehouse_id,SUM(al.level_begin_t) begin_t,
                 SUM(al.level_end_t) end_t
          FROM acid_levels al JOIN acid_tanks t ON t.id=al.tank_id
          GROUP BY al.date,t.warehouse_id
        ), used AS (
          SELECT ad.date,b.acid_warehouse_id warehouse_id,SUM(ad.acid_tons) consumption
          FROM acid_distribution ad JOIN blocks b ON b.id=ad.block_id
          GROUP BY ad.date,b.acid_warehouse_id
        )
        SELECT COUNT(*) FROM levels l
        LEFT JOIN trucks t ON t.date=l.date AND t.warehouse_id=l.warehouse_id
        LEFT JOIN used u ON u.date=l.date AND u.warehouse_id=l.warehouse_id
        WHERE ABS(ROUND(
          (l.begin_t+COALESCE(t.receipts,0)-l.end_t)-COALESCE(u.consumption,0), 3
        ))>0.001
        """
    )
    if bad_trucks or bad_levels or level_breaks or balance_errors:
        errors.append(
            f"Acid storage errors: trucks={bad_trucks}, levels={bad_levels}, "
            f"continuity={level_breaks}, balance_over_1kg={balance_errors}"
        )

    mean_metal = scalar(
        """
        SELECT AVG(metal_mg_l) FROM metal_analyses m
        WHERE m.date=(SELECT MAX(m2.date) FROM metal_analyses m2 WHERE m2.block_id=m.block_id)
        """
    )
    if not 190.0 <= mean_metal <= 200.0:
        errors.append(f"Mean metal is outside target: {mean_metal:.3f} mg/l")
    foreign_keys = list(con.execute("PRAGMA foreign_key_check"))
    if foreign_keys:
        errors.append(f"Foreign key errors: {len(foreign_keys)}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Replace demo data with one operational month")
    parser.add_argument("--replace", action="store_true", help="confirm destructive replacement")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()
    if not args.replace:
        raise SystemExit("Refusing to replace data without --replace")

    run_all(args.db)
    rng = random.Random(SEED)
    today = date.today()
    end_day = today - timedelta(days=1)
    start_day = today - timedelta(days=DAYS)
    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("BEGIN IMMEDIATE")
        clear_operational_data(con)
        blocks, tanks = insert_master_data(con, rng, start_day)
        insert_month(con, rng, blocks, tanks, start_day, end_day)
        con.commit()
        con.execute("PRAGMA foreign_keys=ON")
        errors = verify(con, today)
        if errors:
            raise RuntimeError("Verification failed:\n- " + "\n- ".join(errors))
        print(f"Database: {args.db}")
        print(f"Historical period: {start_day} .. {end_day}")
        print(f"Current open empty day: {today}")
        print(f"Blocks: {con.execute('SELECT COUNT(*) FROM blocks').fetchone()[0]}")
        print(f"Wells: {con.execute('SELECT COUNT(*) FROM wells').fetchone()[0]}")
        print(f"Daily readings: {con.execute('SELECT COUNT(*) FROM daily_readings').fetchone()[0]}")
        print(f"Truck deliveries: {con.execute('SELECT COUNT(*) FROM acid_truck_deliveries').fetchone()[0]}")
        print("Verification: OK")
    except Exception:
        if con.in_transaction:
            con.rollback()
        raise
    finally:
        con.close()


if __name__ == "__main__":
    main()
