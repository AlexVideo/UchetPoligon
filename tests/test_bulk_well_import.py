from __future__ import annotations

import sqlite3

import pytest

from core.db.dao import Database, ValidationError
from core.db.migrate import run_all
from core.services.structure import StructureService


def test_bulk_well_import_previews_adds_and_only_fills_missing_values(tmp_path):
    db_path = tmp_path / "bulk-wells.db"
    run_all(db_path)
    service = StructureService(Database(str(db_path)))

    block_id = service.add_block("Существующий блок")
    service.add_well(
        block_id,
        "01",
        "PR",
        coord_x=777.0,
        vr_pipeline_id=None,
    )
    table = (
        "Блок\tСкважина\tY\tX\tZ\tГлубина\tВерх фильтра\tНиз фильтра\n"
        "Существующий блок\t01\t100,5\t999\t250\t80\t60\t75\n"
        "Существующий блок\t2\t101\t201\t251\t81\t61\t76\n"
        "Новый блок\t03\t102\t202\t252\t82\t62\t77"
    )

    rows = service.parse_bulk_well_table(table)
    plan = service.preview_bulk_wells(rows)

    assert len(plan) == 3
    assert "будут дополнены" in plan[0]["message"]
    assert "X" not in [
        label
        for key, label in service.BULK_WELL_FIELDS
        if key in plan[0]["updates"]
    ]
    assert plan[1]["create_well"] is True
    assert plan[1]["mode"] == "VR"
    assert plan[2]["create_block"] is True
    assert plan[2]["mode"] == "PR"

    result = service.apply_bulk_wells(rows)
    assert result == {"blocks": 1, "wells": 2, "fields": 17, "unchanged": 0}

    with sqlite3.connect(db_path) as connection:
        existing = connection.execute(
            """SELECT coord_y,coord_x,coord_z,depth_m,filter_from_m,filter_to_m
               FROM wells WHERE block_id=? AND well_no='01'""",
            (block_id,),
        ).fetchone()
        assert existing == (100.5, 777.0, 250.0, 80.0, 60.0, 75.0)
        new_vr = connection.execute(
            """SELECT w.type,w.coord_y,w.coord_x,w.depth_m,wpc.vr_pipeline_id
               FROM wells w
               JOIN well_pipeline_connections wpc ON wpc.well_id=w.id
               WHERE w.block_id=? AND w.well_no='2'""",
            (block_id,),
        ).fetchone()
        assert new_vr[:4] == ("VR", 101.0, 201.0, 81.0)
        assert new_vr[4] is not None
        new_block = connection.execute(
            "SELECT id FROM blocks WHERE block_no='Новый блок'"
        ).fetchone()
        assert new_block is not None

    assert service.apply_bulk_wells(rows) == {
        "blocks": 0, "wells": 0, "fields": 0, "unchanged": 3
    }


@pytest.mark.parametrize(
    "table,message",
    (
        ("Блок\t\t1\t2", "блок и скважина"),
        ("Блок\t01\tне число\t2", "Y"),
        ("Блок\t01\t1\t2\t3\t50\t70\t60", "верх фильтра"),
    ),
)
def test_bulk_well_import_rejects_invalid_rows(tmp_path, table, message):
    db_path = tmp_path / "invalid-bulk-wells.db"
    run_all(db_path)
    service = StructureService(Database(str(db_path)))

    with pytest.raises(ValidationError, match=message):
        rows = service.parse_bulk_well_table(table)
        service.preview_bulk_wells(rows)
