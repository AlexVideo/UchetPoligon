from core.db.dao import Database
from core.services.rvr import RvrService


def test_rvr_journal_summary_and_effectiveness():
    db = Database()
    service = RvrService(db)
    filters = service.structure_filters()
    assert set(filters) == {"flanks", "warehouses", "cells", "sites"}
    block_id = db.create_block("RVR-TEST-BLOCK")
    well_id = db.create_well(block_id, "000-RVR-TEST", "PR")
    type_id = service.save_type(
        "Тестовая обработка РВР", "Т-РВР", "#336699"
    )
    event_id = None
    try:
        with db.connect() as con:
            con.executemany(
                """
                INSERT INTO daily_readings(
                    date,block_id,well_id,daily_pr_debit_m3h,status
                ) VALUES (?,?,?,?, 'draft')
                """,
                (
                    ("2031-01-07", block_id, well_id, 5.0),
                    ("2031-01-08", block_id, well_id, 6.0),
                    ("2031-01-09", block_id, well_id, 7.0),
                    ("2031-01-10", block_id, well_id, 5.0),
                    ("2031-01-11", block_id, well_id, 7.0),
                    ("2031-01-12", block_id, well_id, 8.0),
                    ("2031-01-13", block_id, well_id, 9.0),
                ),
            )
        event_id = service.add_event(
            "2031-01-10", well_id, type_id, "Проверка журнала"
        )
        event = service.events(block_id=block_id)[0]
        assert event["short_code"] == "Т-РВР"
        assert event["well_type"] == "PR"
        assert service.daily_summary("2031-01-10")[0]["count"] == 1

        effectiveness = service.effectiveness(event_id)
        assert effectiveness["metric_name"] == "Дебит ПР"
        assert effectiveness["comparison"][0]["value"] == 6.0
        three_days = effectiveness["comparison"][3]
        assert three_days["value"] == 8.0
        assert three_days["delta"] == 2.0

        assert service.archive_or_delete_type(type_id) == "archived"
        archived = next(row for row in service.list_types() if row["id"] == type_id)
        assert archived["is_active"] == 0
        assert service.events(block_id=block_id)[0]["type_name"] == (
            "Тестовая обработка РВР"
        )
    finally:
        with db.connect() as con:
            if event_id is not None:
                con.execute("DELETE FROM rvr_events WHERE id=?", (event_id,))
            con.execute("DELETE FROM daily_readings WHERE well_id=?", (well_id,))
            con.execute("DELETE FROM well_mode_history WHERE well_id=?", (well_id,))
            con.execute("DELETE FROM wells WHERE id=?", (well_id,))
            con.execute("DELETE FROM blocks WHERE id=?", (block_id,))
            con.execute("DELETE FROM rvr_types WHERE id=?", (type_id,))
