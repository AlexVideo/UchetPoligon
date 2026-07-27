from core.db.dao import Database
from core.db.migrate import run_all
from core.services.block_overview import BlockOverviewService


def test_overview_uses_latest_well_analysis_and_radius_formula(tmp_path):
    path = tmp_path / "overview.db"
    run_all(path)
    db = Database(str(path))
    with db.connect() as con:
        block = con.execute("INSERT INTO blocks(block_no) VALUES ('B-1')").lastrowid
        pr = con.execute(
            "INSERT INTO wells(block_id,well_no,type) VALUES (?,'001','PR')", (block,)
        ).lastrowid
        vr = con.execute(
            """INSERT INTO wells(block_id,well_no,type,filter_from_m,filter_to_m)
               VALUES (?,'1','VR',10,20)""", (block,)
        ).lastrowid
        vp = con.execute(
            "INSERT INTO vr_pipelines(block_id,pipeline_no,name) VALUES (?,1,'ВР-1')", (block,)
        ).lastrowid
        ap = con.execute(
            "INSERT INTO acid_pipelines(block_id,pipeline_no,vr_pipeline_id,name) VALUES (?,1,?,'К-1')",
            (block, vp),
        ).lastrowid
        con.execute(
            "INSERT INTO well_pipeline_connections(well_id,vr_pipeline_id,acid_pipeline_id,connection_date,mode) VALUES (?,?,?,'2026-01-01','VR+ACID')",
            (vr, vp, ap),
        )
        con.execute(
            "INSERT INTO collector_regulation_history(effective_date,acid_pipeline_id,target_gpl) VALUES ('2026-01-01',?,10)",
            (ap,),
        )
        con.execute(
            """INSERT INTO daily_readings(date,block_id,well_id,pr_counter_prev_eff,
               pr_counter_curr,daily_pr_debit_m3h) VALUES ('2026-01-01',?,?,0,100,5)""",
            (block, pr),
        )
        con.execute(
            """INSERT INTO daily_readings(date,block_id,well_id,vr_volume_m3,
               daily_vr_injectivity_m3h) VALUES ('2026-01-01',?,?,230,4)""",
            (block, vr),
        )
        con.execute(
            "INSERT INTO metal_analyses(date,block_id,well_id,metal_mg_l,ph) VALUES ('2026-01-01',?,?,100,2)",
            (block, pr),
        )
        con.execute(
            "INSERT INTO metal_analyses(date,block_id,well_id,metal_mg_l,ph) VALUES ('2026-01-02',?,?,200,1.8)",
            (block, pr),
        )
    service = BlockOverviewService(db)
    pr_row = service.pr_summary(block)[0]
    vr_row = service.vr_summary(block)[0]
    assert pr_row["metal"] == 200
    assert pr_row["kg_total"] == 20
    assert round(vr_row["radius_m"], 6) == round((230 / (3.141592653589793 * 10 * .23)) ** .5, 6)
    assert vr_row["acid_t"] == 2.3


def test_grid_settings_are_persistent(tmp_path):
    path = tmp_path / "grid_settings.db"
    run_all(path)
    service = BlockOverviewService(Database(str(path)))
    settings = service.grid_settings("PR")
    rows = settings["rows"]
    rows[0].update({
        "visible": False, "orientation": "vertical",
        "font_size": 11, "color": "#123456",
    })
    service.save_grid_settings("PR", 73, rows, 12)
    restored = BlockOverviewService(Database(str(path))).grid_settings("PR")
    assert restored["column_width"] == 73
    assert restored["data_font_size"] == 12
    assert restored["rows"][0]["visible"] is False
    assert restored["rows"][0]["orientation"] == "vertical"
    assert restored["rows"][0]["font_size"] == 11
    assert restored["rows"][0]["color"] == "#123456"
