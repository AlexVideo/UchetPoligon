from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from openpyxl import load_workbook

from core.db.migrate import DB_PATH, run_all


SOURCE = Path(r"C:\Users\Alex\Documents\Координаты.xlsm")
DAYS = 30
SEED = 20260722
DENSITY = 1.82


def convex_hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for point in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    upper: list[tuple[float, float]] = []
    for point in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def padded_polygon(points: list[tuple[float, float]]) -> str:
    hull = convex_hull(points)
    cx = sum(x for x, _ in hull) / len(hull)
    cy = sum(y for _, y in hull) / len(hull)
    expanded = []
    for x, y in hull:
        distance = math.hypot(x - cx, y - cy) or 1.0
        pad = 18.0
        expanded.append([x + pad * (x - cx) / distance, y + pad * (y - cy) / distance])
    expanded.append(expanded[0])
    return json.dumps({"type": "Polygon", "coordinates": [expanded]}, ensure_ascii=False)


def read_source(path: Path) -> dict[str, list[dict]]:
    wb = load_workbook(path, read_only=True, data_only=True, keep_vba=True)
    ws = wb[wb.sheetnames[0]]
    blocks: dict[str, list[dict]] = defaultdict(list)
    duplicates: dict[tuple[str, str], int] = defaultdict(int)
    for row_no, values in enumerate(ws.iter_rows(min_row=2, max_col=4, values_only=True), 2):
        block, raw_well, raw_x, raw_y = values
        if block is None and raw_well is None:
            continue
        block = str(block).strip()
        well = str(raw_well).strip()
        if well.endswith(".0"):
            well = well[:-2]
        x, y = float(raw_x), float(raw_y)
        well_type = "PR" if well.startswith("0") else "VR"
        # In the source these 24 injection points are the only group with reversed axes.
        if block == "1-16-1-1" and well_type == "VR" and x > 90_000 and y < 90_000:
            x, y = y, x
        duplicates[(block, well)] += 1
        stored_well = well if duplicates[(block, well)] == 1 else f"{well}-{duplicates[(block, well)]}"
        blocks[block].append({
            "well_no": stored_well, "source_well_no": well, "type": well_type,
            "x": x, "y": y, "source_row": row_no,
        })
    wb.close()
    return dict(blocks)


def exists(con: sqlite3.Connection, table: str) -> bool:
    return con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def clear_old_dataset(con: sqlite3.Connection) -> None:
    tables = [
        "audit_log", "acid_day_status", "acid_truck_deliveries", "acid_distribution",
        "acid_levels", "acid_tank_density", "acid_warehouse_density", "acid_deliveries",
        "acid_consumption", "daily_summaries", "acid_pipeline_readings",
        "daily_collector_regulations", "daily_well_regulations",
        "collector_regulation_history", "well_regulation_history",
        "well_pipeline_connections", "block_acidity_analyses", "metal_analyses",
        "acid_analyses", "block_analyses", "analyses", "repair_works", "downtimes",
        "rvr_events", "daily_readings", "well_mode_history", "block_mode_history",
        "acid_pipelines", "vr_pipelines", "wells", "blocks",
    ]
    for table in tables:
        if exists(con, table):
            con.execute(f'DELETE FROM "{table}"')
    if exists(con, "sqlite_sequence"):
        con.executemany("DELETE FROM sqlite_sequence WHERE name=?", [(name,) for name in tables])


def ensure_reference_data(con: sqlite3.Connection) -> tuple[list[int], list[int], list[int], list[int]]:
    def active_ids(table: str) -> list[int]:
        return [row[0] for row in con.execute(f"SELECT id FROM {table} ORDER BY id")]

    warehouses = active_ids("acid_warehouses")
    if len(warehouses) < 2:
        for index in range(len(warehouses) + 1, 3):
            warehouses.append(con.execute(
                "INSERT INTO acid_warehouses(name,capacity_m3,status) VALUES (?,600,'active')",
                (f"ССК-{index}",),
            ).lastrowid)
    cells = active_ids("vl_cells")
    while len(cells) < 2:
        index = len(cells) + 1
        cells.append(con.execute(
            "INSERT INTO vl_cells(name,sort_order) VALUES (?,?)", (f"Ячейка ВЛ-{index}", index)
        ).lastrowid)
    sites = active_ids("production_sites")
    while len(sites) < 5:
        index = len(sites) + 1
        sites.append(con.execute(
            "INSERT INTO production_sites(name,sort_order) VALUES (?,?)", (f"Участок-{index}", index)
        ).lastrowid)
    flanks = active_ids("flanks")
    while len(flanks) < 2:
        index = len(flanks) + 1
        flanks.append(con.execute(
            "INSERT INTO flanks(name,sort_order) VALUES (?,?)", (f"Фланг-{index}", index)
        ).lastrowid)
    return warehouses[:2], cells[:2], sites[:5], flanks[:2]


def ensure_tanks(con: sqlite3.Connection, warehouses: list[int]) -> dict[int, list[int]]:
    result: dict[int, list[int]] = {}
    for warehouse_index, warehouse_id in enumerate(warehouses, 1):
        tank_ids = [r[0] for r in con.execute(
            "SELECT id FROM acid_tanks WHERE warehouse_id=? AND is_active=1 ORDER BY id", (warehouse_id,)
        )]
        while len(tank_ids) < 2:
            number = len(tank_ids) + 1
            tank_id = con.execute(
                """INSERT INTO acid_tanks(name,capacity_t,capacity_m3,height_cm,is_active,warehouse_id)
                   VALUES (?,546,300,600,1,?)""",
                (f"ССК-{warehouse_index}-Е{number}", warehouse_id),
            ).lastrowid
            con.executemany(
                "INSERT INTO tank_calibration(tank_id,cm,tons,volume_m3) VALUES (?,?,?,?)",
                [(tank_id, cm, round(cm * 0.91, 6), round(cm * 0.5, 6)) for cm in range(601)],
            )
            tank_ids.append(tank_id)
        result[warehouse_id] = tank_ids[:2]
    return result


def insert_structure(con, source, refs, start_day, rng):
    warehouses, cells, sites, flanks = refs
    blocks: list[dict] = []
    for index, (block_no, source_wells) in enumerate(source.items()):
        warehouse_id = warehouses[index % len(warehouses)]
        flank_id = flanks[0 if block_no.startswith("1-") else 1]
        flank_name = con.execute("SELECT name FROM flanks WHERE id=?", (flank_id,)).fetchone()[0]
        cell_id = cells[index % len(cells)]
        cell_name = con.execute("SELECT name FROM vl_cells WHERE id=?", (cell_id,)).fetchone()[0]
        block_id = con.execute(
            """INSERT INTO blocks(block_no,flank,cell,regime,status,dashboard_order,
                   acid_warehouse_id,vl_cell_id,site_id,flank_id,shape_geojson,coord_sys,
                   vr_pipelines_count,acid_pipelines_count)
               VALUES (?,?,?,'рабочий','active',?,?,?,?,?,?,?,2,2)""",
            (block_no, flank_name, cell_name, index + 1, warehouse_id, cell_id,
             sites[index % len(sites)], flank_id,
             padded_polygon([(w["x"], w["y"]) for w in source_wells]),
             "Система координат файла «Координаты.xlsm»"),
        ).lastrowid
        con.execute(
            "INSERT INTO block_mode_history(block_id,mode,date_from,note) VALUES (?,'active',?,'Импорт координат')",
            (block_id, start_day.isoformat()),
        )
        pipelines = []
        for no in (1, 2):
            vr_id = con.execute(
                "INSERT INTO vr_pipelines(block_id,pipeline_no,name) VALUES (?,?,?)",
                (block_id, no, f"ВР-{no}"),
            ).lastrowid
            acidity = round(rng.uniform(5, 10) if no == 1 else rng.uniform(15, 20), 1)
            acid_id = con.execute(
                """INSERT INTO acid_pipelines(block_id,pipeline_no,vr_pipeline_id,name,regulation_acidity_gpl)
                   VALUES (?,?,?,?,?)""", (block_id, no, vr_id, f"К-{no}", acidity)
            ).lastrowid
            con.execute(
                "INSERT INTO collector_regulation_history(effective_date,acid_pipeline_id,target_gpl) VALUES (?,?,?)",
                (start_day.isoformat(), acid_id, acidity),
            )
            pipelines.append({"vr": vr_id, "acid": acid_id, "acidity": acidity, "no": no})
        wells = []
        vr_counter = 0
        for item in source_wells:
            well_id = con.execute(
                """INSERT INTO wells(block_id,well_no,type,current_mode,coord_x,coord_y,status,coord_sys)
                   VALUES (?,?,?,?,?,?,'active',?)""",
                (block_id, item["well_no"], item["type"], item["type"], item["x"], item["y"],
                 "Система координат файла «Координаты.xlsm»"),
            ).lastrowid
            target = round(rng.uniform(6, 8) if item["type"] == "PR" else rng.uniform(3, 5), 1)
            con.execute(
                "INSERT INTO well_regulation_history(effective_date,well_id,target_m3h) VALUES (?,?,?)",
                (start_day.isoformat(), well_id, target),
            )
            if item["type"] == "VR":
                pipe = pipelines[vr_counter % 2]
                vr_counter += 1
                con.execute(
                    """INSERT INTO well_pipeline_connections(well_id,vr_pipeline_id,acid_pipeline_id,
                       connection_date,mode,note) VALUES (?,?,?,?, 'VR+ACID','Импорт координат')""",
                    (well_id, pipe["vr"], pipe["acid"], start_day.isoformat()),
                )
                pipeline_no = pipe["no"]
            else:
                con.execute(
                    "INSERT INTO well_pipeline_connections(well_id,connection_date,mode,note) VALUES (?,?,'PR','Импорт координат')",
                    (well_id, start_day.isoformat()),
                )
                pipeline_no = None
            wells.append({"id": well_id, "type": item["type"], "target": target,
                          "no": item["well_no"], "pipeline_no": pipeline_no})
        blocks.append({"id": block_id, "no": block_no, "warehouse": warehouse_id,
                       "wells": wells, "pipelines": pipelines,
                       "metal": rng.uniform(175, 215)})
    con.execute(
        "INSERT OR REPLACE INTO app_meta(key,value) VALUES ('coordinate_system',?)",
        ("Система координат файла «Координаты.xlsm»",),
    )
    return blocks


def split_receipt(total: float) -> list[float] | None:
    for count in range(1, 30):
        if 35 * count <= total <= 43 * count:
            base = round(total / count, 3)
            result = [base] * count
            result[-1] = round(total - sum(result[:-1]), 3)
            return result
    return None


def insert_history(con, blocks, tanks_by_warehouse, start_day, rng):
    pr_counters = {w["id"]: 0.0 for b in blocks for w in b["wells"] if w["type"] == "PR"}
    acid_counters = {p["acid"]: 0.0 for b in blocks for p in b["pipelines"]}
    tank_cm = {tank: 380 + rng.randint(-10, 10) for ids in tanks_by_warehouse.values() for tank in ids}
    previous_times = {w["id"]: rng.randint(1200, 1320) for b in blocks for w in b["wells"]}
    truck_serial = 1
    for day_index in range(DAYS):
        day = start_day + timedelta(days=day_index)
        day_text = day.isoformat()
        total_pr = total_vr = 0.0
        block_acid_pre: dict[int, float] = {}
        warehouse_blocks: dict[int, list[tuple[int, float]]] = defaultdict(list)
        for block in blocks:
            pipeline_vr = defaultdict(float)
            for well in block["wells"]:
                current_time = rng.randint(1200, 1320)
                elapsed = 24 + (current_time - previous_times[well["id"]]) / 60
                worked = round(max(19.0, min(23.8, elapsed - rng.uniform(.3, 1.4))), 3)
                previous_times[well["id"]] = current_time
                if well["type"] == "PR":
                    rate = max(6, min(8, well["target"] + rng.uniform(-.35, .35)))
                    prev = pr_counters[well["id"]]
                    volume = round(rate * worked, 3)
                    curr = round(prev + volume, 3)
                    pr_counters[well["id"]] = curr
                    total_pr += volume
                    values = (prev, curr, 0.0, round(volume / worked, 3))
                else:
                    rate = max(3, min(5, well["target"] + rng.uniform(-.3, .3)))
                    volume = round(rate * worked, 3)
                    pipeline_vr[well["pipeline_no"]] += volume
                    total_vr += volume
                    values = (0.0, 0.0, volume, round(volume / worked, 3))
                con.execute(
                    """INSERT INTO daily_readings(date,block_id,well_id,pr_counter_prev_eff,
                       pr_counter_curr,pr_hours,pr_downtime_h,vr_volume_m3,vr_hours,vr_downtime_h,
                       status,created_by,validated_by,validated_at,approved_by,approved_at,
                       reading_time,reading_time_prev,daily_pr_debit_m3h,daily_vr_injectivity_m3h)
                       VALUES (?,?,?,?,?,24,?, ?,24,?,'approved','dispatcher','dispatcher',?,
                               'technologist',?,?,?,?,?)""",
                    (day_text, block["id"], well["id"], values[0], values[1], round(24-worked,3),
                     values[2], round(24-worked,3), f"{day_text} 23:00:00", f"{day_text} 23:30:00",
                     f"{current_time//60:02d}:{current_time%60:02d}",
                     f"{(current_time-30)%1440//60:02d}:{(current_time-30)%60:02d}",
                     values[3] if well["type"] == "PR" else None,
                     values[3] if well["type"] == "VR" else None),
                )
                con.execute(
                    "INSERT INTO daily_well_regulations(date,block_id,well_id,well_type,target_m3h,source_effective_date) VALUES (?,?,?,?,?,?)",
                    (day_text, block["id"], well["id"], well["type"], well["target"], start_day.isoformat()),
                )
            block_acid = 0.0
            for pipe in block["pipelines"]:
                con.execute(
                    "INSERT INTO daily_collector_regulations(date,block_id,acid_pipeline_id,target_gpl,source_effective_date) VALUES (?,?,?,?,?)",
                    (day_text, block["id"], pipe["acid"], pipe["acidity"], start_day.isoformat()),
                )
                actual_acidity = round(max(0, pipe["acidity"] + rng.uniform(-.5, .5)), 1)
                volume_m3 = pipeline_vr[pipe["no"]] * actual_acidity / 1000 / DENSITY
                prev = acid_counters[pipe["acid"]]
                curr = round(prev + volume_m3, 3)
                measured = round(curr - prev, 3)
                acid_counters[pipe["acid"]] = curr
                con.execute(
                    """INSERT INTO acid_pipeline_readings(date,acid_pipeline_id,counter_prev_eff,
                       counter_curr,volume_m3,hours,downtime_h,reading_time,reading_time_prev,
                       density_t_per_m3,note) VALUES (?,?,?,?,?,24,0,'21:00','21:00',?,?)""",
                    (day_text, pipe["acid"], prev, curr, measured, DENSITY,
                     f"Кислотность ВР: {actual_acidity:.1f} г/л"),
                )
                con.execute(
                    """INSERT INTO block_acidity_analyses(date,block_id,metric_name,value,
                       sample_no,lab_name,note) VALUES (?,?,?,?,?,'Лаборатория','Ежедневный анализ ВР')""",
                    (day_text, block["id"], f"К-{pipe['no']} кислотность, г/л", actual_acidity,
                     f"VR-{day:%m%d}-{block['id']}-{pipe['no']}"),
                )
                block_acid += measured * DENSITY
            block_acid = round(block_acid, 3)
            block_acid_pre[block["id"]] = block_acid
            warehouse_blocks[block["warehouse"]].append((block["id"], block_acid))
            if day_index % 7 == 0:
                con.execute(
                    """INSERT INTO metal_analyses(date,block_id,metal_mg_l,ph,sample_no,lab_name,note)
                       VALUES (?,?,?,?,?,'Лаборатория','Общий ПР по блоку')""",
                    (day_text, block["id"], round(block["metal"] + rng.uniform(-4,4), 3),
                     round(rng.uniform(1.6,2.2),2), f"PR-B-{day:%m%d}-{block['id']}"),
                )
            if day_index % 14 == 0:
                for well in (w for w in block["wells"] if w["type"] == "PR"):
                    con.execute(
                        """INSERT INTO metal_analyses(date,block_id,well_id,metal_mg_l,ph,sample_no,lab_name,note)
                           VALUES (?,?,?,?,?,?,'Лаборатория','Анализ скважины ПР')""",
                        (day_text, block["id"], well["id"],
                         round(block["metal"] + rng.uniform(-10,10),3), round(rng.uniform(1.6,2.2),2),
                         f"PR-W-{day:%m%d}-{well['id']}"),
                    )

        actual_total = 0.0
        for warehouse_id, shares in warehouse_blocks.items():
            preliminary = round(sum(value for _, value in shares), 3)
            begin_cm = sum(tank_cm[t] for t in tanks_by_warehouse[warehouse_id])
            chosen = None
            for delta_cm in sorted(range(-30, 31), key=abs):
                end_cm = begin_cm + delta_cm
                receipt = round(preliminary + delta_cm * 0.5 * DENSITY, 3)
                loads = split_receipt(receipt)
                if loads and 500 <= end_cm <= 1000:
                    chosen = end_cm, receipt, loads
                    break
            if chosen is None:
                raise RuntimeError(f"Не удалось сбалансировать {warehouse_id} за {day_text}")
            end_total_cm, receipt, loads = chosen
            for load in loads:
                con.execute(
                    """INSERT INTO acid_truck_deliveries(date,vehicle_plate,ttn_number,mass_t,
                       warehouse_id,note,created_by) VALUES (?,?,?,?,?,'Серная кислота','dispatcher')""",
                    (day_text, f"А{truck_serial:03d}СК96", f"ТТН-{day:%Y%m%d}-{truck_serial:04d}", load, warehouse_id),
                )
                truck_serial += 1
            tanks = tanks_by_warehouse[warehouse_id]
            end_values = [end_total_cm // 2, end_total_cm - end_total_cm // 2]
            for tank, end_cm in zip(tanks, end_values):
                begin = tank_cm[tank]
                con.execute(
                    "INSERT INTO acid_tank_density(date,tank_id,density_kg_m3,reading_time) VALUES (?,?,1820,'00:00')",
                    (day_text, tank),
                )
                con.execute(
                    """INSERT INTO acid_levels(date,tank_id,level_begin_t,level_end_t,
                       level_begin_cm,level_end_cm,level_begin_m3,level_end_m3,density_t_per_m3,
                       reading_time,note) VALUES (?,?,?,?,?,?,?,?,1.82,'00:00','Съём уровня по градуировке')""",
                    (day_text, tank, round(begin*.91,3), round(end_cm*.91,3), begin, end_cm,
                     round(begin*.5,3), round(end_cm*.5,3)),
                )
                tank_cm[tank] = end_cm
            con.execute(
                "INSERT INTO acid_warehouse_density(date,warehouse_id,density_kg_m3,reading_time) VALUES (?,?,1820,'00:00')",
                (day_text, warehouse_id),
            )
            # Exact 1 kg reconciliation: the final block receives the rounding remainder.
            allocated = 0.0
            for position, (block_id, value) in enumerate(shares):
                final = round(preliminary - allocated, 3) if position == len(shares)-1 else round(value, 3)
                allocated = round(allocated + final, 3)
                con.execute(
                    "INSERT INTO acid_distribution(date,block_id,acid_tons,method,note) VALUES (?,?,?,'баланс ССК','Распределено по доле расходомеров')",
                    (day_text, block_id, final),
                )
            actual_total += preliminary
        con.execute(
            """INSERT INTO acid_day_status(date,warehouse_consumption_t,allocated_t,delta_t,status,
               calculated_at,reconciled_at,approved_at,updated_at)
               VALUES (?,?,?,?, 'approved',?,?,?,?)""",
            (day_text, round(actual_total,3), round(actual_total,3), 0.0,
             f"{day_text} 22:30:00", f"{day_text} 22:40:00", f"{day_text} 23:00:00", f"{day_text} 23:00:00"),
        )
        con.execute(
            """INSERT INTO daily_summaries(date,total_vr_volume_m3,total_pr_volume_m3,
               total_acid_consumption_m3,total_acid_consumption_tons,status,created_by,
               validated_by,validated_at,approved_by,approved_at,technologist_comment)
               VALUES (?,?,?,?,?,'approved','dispatcher','dispatcher',?,'technologist',?,
                       'Данные проверены и закрыты')""",
            (day_text, round(total_vr,3), round(total_pr,3), round(actual_total/DENSITY,3),
             round(actual_total,3), f"{day_text} 22:40:00", f"{day_text} 23:00:00"),
        )


def verify(con, source, open_day):
    errors = []
    scalar = lambda sql, p=(): con.execute(sql, p).fetchone()[0]
    if scalar("SELECT COUNT(*) FROM blocks") != len(source): errors.append("block count")
    if scalar("SELECT COUNT(*) FROM wells") != sum(map(len, source.values())): errors.append("well count")
    if scalar("SELECT COUNT(*) FROM wells WHERE type='PR'") != 214: errors.append("PR count")
    if scalar("SELECT COUNT(*) FROM wells WHERE type='VR'") != 420: errors.append("VR count")
    if scalar("SELECT COUNT(DISTINCT date) FROM daily_summaries") != DAYS: errors.append("history days")
    if scalar("SELECT COUNT(*) FROM daily_readings WHERE date=?", (open_day.isoformat(),)): errors.append("open day readings")
    if scalar("SELECT COUNT(*) FROM metal_analyses WHERE ph NOT BETWEEN 1.6 AND 2.2"): errors.append("pH")
    if scalar("SELECT COUNT(*) FROM blocks WHERE shape_geojson IS NULL"): errors.append("polygons")
    if scalar("SELECT COUNT(*) FROM daily_readings") != 634 * DAYS: errors.append("daily readings")
    if list(con.execute("PRAGMA foreign_key_check")): errors.append("foreign keys")
    if errors: raise RuntimeError("Проверка не пройдена: " + ", ".join(errors))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if not args.replace:
        raise SystemExit("Для замены данных нужен флаг --replace")
    source = read_source(args.source)
    run_all(args.db)
    rng = random.Random(SEED)
    open_day = date.today()
    start_day = open_day - timedelta(days=DAYS)
    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("BEGIN IMMEDIATE")
        clear_old_dataset(con)
        refs = ensure_reference_data(con)
        tanks = ensure_tanks(con, refs[0])
        blocks = insert_structure(con, source, refs, start_day, rng)
        insert_history(con, blocks, tanks, start_day, rng)
        con.commit()
        con.execute("PRAGMA foreign_keys=ON")
        verify(con, source, open_day)
        print(f"Источник: {args.source}")
        print(f"Блоков: {len(source)}; скважин: {sum(map(len, source.values()))}; ПР: 214; ВР: 420")
        print(f"История: {start_day} .. {open_day - timedelta(days=1)}")
        print(f"Открытые пустые сутки: {open_day}")
        print("Проверка: OK")
    except Exception:
        if con.in_transaction: con.rollback()
        raise
    finally:
        con.close()


if __name__ == "__main__":
    main()
