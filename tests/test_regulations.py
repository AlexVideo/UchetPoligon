from core.db.dao import Database
from core.services.regulations import RegulationService


def test_regulations_are_effective_dated_and_snapshotted():
    db = Database()
    service = RegulationService(db)
    block_id = db.create_block("REG-TEST")
    vr_well = db.create_well(block_id, "REG-VR", "VR", current_mode="VR")
    pr_well = db.create_well(block_id, "REG-PR", "PR", current_mode="PR")
    with db.connect() as con:
        vr_pipeline = con.execute(
            "INSERT INTO vr_pipelines(block_id, pipeline_no, name) VALUES (?, 1, 'REG-VR-1')",
            (block_id,),
        ).lastrowid
        acid_pipeline = con.execute(
            """
            INSERT INTO acid_pipelines(block_id, pipeline_no, vr_pipeline_id, name)
            VALUES (?, 1, ?, 'REG-K-1')
            """,
            (block_id, vr_pipeline),
        ).lastrowid
        con.executemany(
            "INSERT INTO well_regulation_history(effective_date, well_id, target_m3h) VALUES ('2026-01-01', ?, ?)",
            ((vr_well, 4.0), (pr_well, 7.0)),
        )
        con.execute(
            "INSERT INTO collector_regulation_history(effective_date, acid_pipeline_id, target_gpl) VALUES ('2026-01-01', ?, 8.0)",
            (acid_pipeline,),
        )
    try:
        old = service.values_for_block(block_id, "2026-01-01")
        assert old["vr"][0]["target_m3h"] == 4.0
        assert old["pr"][0]["target_m3h"] == 7.0
        assert old["collectors"][0]["target_gpl"] == 8.0

        service.save_for_day(
            block_id,
            "2026-01-02",
            [(vr_well, 4.5)],
            [(pr_well, 7.5)],
            [(acid_pipeline, 9.0)],
        )
        assert service.values_for_block(block_id, "2026-01-01")["vr"][0]["target_m3h"] == 4.0
        assert service.values_for_block(block_id, "2026-01-03")["vr"][0]["target_m3h"] == 4.5
        assert service.values_for_block(block_id, "2026-01-03")["collectors"][0]["target_gpl"] == 9.0
    finally:
        with db.connect() as con:
            con.execute("DELETE FROM daily_collector_regulations WHERE block_id=?", (block_id,))
            con.execute("DELETE FROM daily_well_regulations WHERE block_id=?", (block_id,))
            con.execute("DELETE FROM collector_regulation_history WHERE acid_pipeline_id=?", (acid_pipeline,))
            con.execute("DELETE FROM well_regulation_history WHERE well_id IN (?,?)", (vr_well, pr_well))
            con.execute("DELETE FROM acid_pipelines WHERE id=?", (acid_pipeline,))
            con.execute("DELETE FROM vr_pipelines WHERE id=?", (vr_pipeline,))
            con.execute("DELETE FROM wells WHERE id IN (?,?)", (vr_well, pr_well))
            con.execute("DELETE FROM blocks WHERE id=?", (block_id,))
