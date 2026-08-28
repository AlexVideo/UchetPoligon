from __future__ import annotations

import json

from core.db.migrate import run_all


def test_autocad_yx_migration_swaps_existing_spatial_data_once(tmp_path):
    db_path = tmp_path / "coordinates.db"
    run_all(db_path)

    import sqlite3

    with sqlite3.connect(db_path) as connection:
        block_id = connection.execute(
            "INSERT INTO blocks(block_no,shape_geojson) VALUES (?,?)",
            (
                "YX-MIGRATION",
                json.dumps(
                    {
                        "type": "Polygon",
                        "coordinates": [[[10, 20, 7], [30, 40, 8], [10, 20, 7]]],
                    }
                ),
            ),
        ).lastrowid
        connection.execute(
            """INSERT INTO wells(
                   block_id,well_no,type,current_mode,coord_x,coord_y
               ) VALUES (?,?,?,?,?,?)""",
            (block_id, "YX-1", "PR", "PR", 10.0, 20.0),
        )
        connection.execute(
            """INSERT INTO map_annotations(kind,geometry_json)
               VALUES ('polyline',?)""",
            (json.dumps({"type": "polyline", "coordinates": [[10, 20], [30, 40]]}),),
        )
        connection.execute(
            "DELETE FROM schema_migrations WHERE filename=?",
            ("045_autocad_yx_coordinates.sql",),
        )

    run_all(db_path)
    # A normal subsequent startup must not exchange the axes again.
    run_all(db_path)

    with sqlite3.connect(db_path) as connection:
        coordinate = connection.execute(
            "SELECT coord_x,coord_y FROM wells WHERE well_no='YX-1'"
        ).fetchone()
        block_geometry = json.loads(
            connection.execute(
                "SELECT shape_geojson FROM blocks WHERE id=?", (block_id,)
            ).fetchone()[0]
        )
        annotation_geometry = json.loads(
            connection.execute(
                "SELECT geometry_json FROM map_annotations ORDER BY id DESC LIMIT 1"
            ).fetchone()[0]
        )

    assert coordinate == (20.0, 10.0)
    assert block_geometry["coordinates"] == [
        [[20, 10, 7], [40, 30, 8], [20, 10, 7]]
    ]
    assert annotation_geometry["coordinates"] == [[20, 10], [40, 30]]
