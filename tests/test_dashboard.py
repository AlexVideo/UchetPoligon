from __future__ import annotations

from datetime import date

from core.db.dao import Database
from core.services.acid import AcidService
from core.services.dashboard import DashboardService
from core.services.daily_workflow import DailyWorkflowService


def _reading(db, day, block_id, well_id, mode):
    values = {
        "date": day,
        "block_id": block_id,
        "well_id": well_id,
        "reading_time": None,
        "reading_time_prev": None,
        "pr_counter_prev_eff": 100 if mode == "PR" else 0,
        "pr_counter_curr": 148 if mode == "PR" else 0,
        "pr_hours": 24 if mode == "PR" else 0,
        "pr_downtime_h": 4 if mode == "PR" else 0,
        "vr_volume_m3": 90 if mode == "VR" else 0,
        "vr_hours": 20 if mode == "VR" else 0,
        "vr_downtime_h": 2 if mode == "VR" else 0,
        "daily_pr_debit_m3h": 2.4 if mode == "PR" else None,
        "daily_vr_injectivity_m3h": 5 if mode == "VR" else None,
        "rvr_type_id": None,
        "comment": None,
        "status": "draft",
        "created_by": "test",
    }
    db.upsert_daily_reading(values)


def test_dashboard_block_calculations():
    db = Database()
    day = "2026-06-01"
    block = db.create_block("DASH-CALC", flank="F-1", vl="VL-1", cell="C-1")
    pr = db.create_well(block, "DASH-PR", "PR")
    vr = db.create_well(block, "DASH-VR", "VR")
    _reading(db, day, block, pr, "PR")
    _reading(db, day, block, vr, "VR")
    with db.connect() as con:
        con.execute(
            "INSERT INTO metal_analyses(date, block_id, metal_mg_l) VALUES (?,?,?)",
            (day, block, 1500.0),
        )
    rows = DashboardService(db).block_summaries(day)
    row = next(item for item in rows if item["block_id"] == block)
    assert row["hourly_injectivity"] == 5
    assert row["daily_injectivity"] == 90
    assert row["hourly_debit"] == 2.4
    assert row["daily_debit"] == 48
    assert row["daily_production_kg"] == 72
    assert row["vr_avg_hours"] == 18
    assert row["pr_avg_hours"] == 20


def test_dashboard_uses_latest_applicable_block_or_well_analysis():
    db = Database()
    day = "2026-06-10"
    block = db.create_block("DASH-METAL-HISTORY")
    first = db.create_well(block, "DASH-METAL-PR-1", "PR")
    second = db.create_well(block, "DASH-METAL-PR-2", "PR")
    _reading(db, day, block, first, "PR")
    _reading(db, day, block, second, "PR")
    with db.connect() as con:
        con.execute(
            "INSERT INTO metal_analyses(date,block_id,metal_mg_l) VALUES (?,?,?)",
            ("2026-06-01", block, 200.0),
        )
        con.execute(
            """INSERT INTO metal_analyses(date,block_id,well_id,metal_mg_l)
               VALUES (?,?,?,?)""",
            ("2026-06-05", block, first, 300.0),
        )
    row = next(
        item for item in DashboardService(db).block_summaries(day)
        if item["block_id"] == block
    )
    assert row["metal_mg_l"] == 250.0
    assert row["daily_production_kg"] == 24.0

    with db.connect() as con:
        con.execute(
            "INSERT INTO metal_analyses(date,block_id,metal_mg_l) VALUES (?,?,?)",
            ("2026-06-08", block, 100.0),
        )
    row = next(
        item for item in DashboardService(db).block_summaries(day)
        if item["block_id"] == block
    )
    assert row["metal_mg_l"] == 100.0
    assert row["daily_production_kg"] == 9.6


def test_acid_is_allocated_inside_each_warehouse():
    db = Database()
    day = "2026-06-02"
    with db.connect() as con:
        first = con.execute(
            "SELECT id FROM acid_warehouses ORDER BY id LIMIT 1"
        ).fetchone()["id"]
        second = con.execute(
            "INSERT INTO acid_warehouses(name) VALUES ('DASH-WH-2')"
        ).lastrowid
    blocks = []
    for index, warehouse_id in enumerate((first, second), start=1):
        block = db.create_block(f"DASH-WH-B{index}")
        well = db.create_well(block, f"DASH-WH-VR{index}", "VR")
        _reading(db, day, block, well, "VR")
        tank = db.insert_tank(f"DASH-WH-T{index}", 500)
        with db.connect() as con:
            con.execute(
                "UPDATE blocks SET acid_warehouse_id=? WHERE id=?",
                (warehouse_id, block),
            )
            con.execute(
                "UPDATE acid_tanks SET warehouse_id=? WHERE id=?",
                (warehouse_id, tank),
            )
            vr_pipeline = con.execute(
                "INSERT INTO vr_pipelines(block_id,pipeline_no,name) VALUES (?,1,?)",
                (block, f"DASH-WH-VRP{index}"),
            ).lastrowid
            acid_pipeline = con.execute(
                """
                INSERT INTO acid_pipelines(block_id,pipeline_no,vr_pipeline_id,name)
                VALUES (?,1,?,?)
                """,
                (block, vr_pipeline, f"DASH-WH-AP{index}"),
            ).lastrowid
            con.execute(
                """
                INSERT INTO acid_pipeline_readings(
                    date,acid_pipeline_id,counter_prev_eff,counter_curr,volume_m3
                ) VALUES (?,?,0,5,5)
                """,
                (day, acid_pipeline),
            )
        AcidService(db).upsert_level(
            day, tank, 100, 90 if index == 1 else 80, recalculate=False
        )
        blocks.append(block)
    allocation = AcidService(db).recalculate_and_store(day)
    by_block = {item["block_id"]: item["acid_tons"] for item in allocation["blocks"]}
    assert allocation["status"] == "allocated"
    assert by_block[blocks[0]] == 10
    assert by_block[blocks[1]] == 20


def test_archived_day_advances_to_empty_next_day():
    db = Database()
    workflow = DailyWorkflowService(db)
    service = DashboardService(db)
    archived = "2026-06-03"
    workflow.create_daily_summary(archived)
    with db.connect() as con:
        con.execute(
            "UPDATE daily_summaries SET status='approved' WHERE date=?", (archived,)
        )
    assert service.get_open_date(today=date(2026, 6, 4)) == "2026-06-04"
    workflow.create_daily_summary("2026-06-04")
    assert service.get_open_date(today=date(2026, 6, 4)) == "2026-06-04"


def test_warehouse_previous_balance_is_visible_before_current_level_entry():
    db = Database()
    service = DashboardService(db)
    with db.connect() as con:
        warehouse_id = con.execute(
            "INSERT INTO acid_warehouses(name) VALUES ('DASH-PREVIOUS-WH')"
        ).lastrowid
    tank_id = db.insert_tank("DASH-PREVIOUS-TANK", 500)
    with db.connect() as con:
        con.execute(
            "UPDATE acid_tanks SET warehouse_id=? WHERE id=?",
            (warehouse_id, tank_id),
        )
    db.insert_acid_level({
        "date": "2026-06-04", "tank_id": tank_id,
        "level_begin_t": 125.0, "level_end_t": 120.5,
        "receipts_t": 0.0, "transfers_in_t": 0.0,
        "transfers_out_t": 0.0, "adjustments_t": 0.0,
    })
    row = next(
        item for item in service.warehouse_summaries("2026-06-05")
        if item["warehouse_id"] == warehouse_id
    )
    assert row["previous_balance_t"] == 120.5
    assert row["receipts_t"] == 0.0
    assert row["current_balance_t"] is None
    assert row["consumption_t"] is None


def test_preliminary_acid_is_shown_until_warehouse_balance_reconciles():
    db = Database()
    day = "2026-06-06"
    block = db.create_block("DASH-PRELIMINARY-ACID")
    tank = db.insert_tank("DASH-PRELIMINARY-TANK", 500)
    with db.connect() as con:
        warehouse = con.execute(
            "INSERT INTO acid_warehouses(name) VALUES ('DASH-PRELIMINARY-WH')"
        ).lastrowid
        con.execute(
            "UPDATE blocks SET acid_warehouse_id=? WHERE id=?", (warehouse, block)
        )
        con.execute(
            "UPDATE acid_tanks SET warehouse_id=? WHERE id=?", (warehouse, tank)
        )
        vr_pipeline = con.execute(
            "INSERT INTO vr_pipelines(block_id,pipeline_no,name) VALUES (?,1,'VR-PRELIM')",
            (block,),
        ).lastrowid
        acid_pipeline = con.execute(
            """
            INSERT INTO acid_pipelines(block_id,pipeline_no,vr_pipeline_id,name)
            VALUES (?,1,?,'ACID-PRELIM')
            """,
            (block, vr_pipeline),
        ).lastrowid
        con.execute(
            "INSERT INTO acid_warehouse_density(date,warehouse_id,density_kg_m3) VALUES (?,?,1820)",
            (day, warehouse),
        )
        con.execute(
            """
            INSERT INTO acid_pipeline_readings(
                date,acid_pipeline_id,counter_prev_eff,counter_curr,volume_m3
            ) VALUES (?,?,100,110,10)
            """,
            (day, acid_pipeline),
        )

    dashboard = DashboardService(db)
    preliminary = next(
        row for row in dashboard.block_summaries(day) if row["block_id"] == block
    )
    assert preliminary["daily_acid_t"] == 18.2
    warehouse_preliminary = next(
        row for row in dashboard.warehouse_summaries(day)
        if row["warehouse_id"] == warehouse
    )
    assert warehouse_preliminary["consumption_t"] == 18.2
    assert warehouse_preliminary["current_balance_t"] is None

    AcidService(db).upsert_level(day, tank, 100, 80, recalculate=False)
    with db.connect() as con:
        con.execute(
            "INSERT INTO acid_distribution(date,block_id,acid_tons,method) VALUES (?,?,20,'test')",
            (day, block),
        )
        con.execute(
            """
            INSERT INTO acid_day_status(date,warehouse_consumption_t,allocated_t,delta_t,status)
            VALUES (?,20,20,0,'reconciled')
            ON CONFLICT(date) DO UPDATE SET status='reconciled'
            """,
            (day,),
        )
    corrected = next(
        row for row in dashboard.block_summaries(day) if row["block_id"] == block
    )
    assert corrected["daily_acid_t"] == 20.0
    warehouse_corrected = next(
        row for row in dashboard.warehouse_summaries(day)
        if row["warehouse_id"] == warehouse
    )
    assert warehouse_corrected["consumption_t"] == 20.0
    assert warehouse_corrected["current_balance_t"] == 80.0
