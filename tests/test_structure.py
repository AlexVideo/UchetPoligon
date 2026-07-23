from core.db.dao import Database
from core.services.structure import StructureService
import pytest


def test_structure_crud_and_block_assignment():
    db = Database()
    service = StructureService(db)
    block_id = db.create_block("STRUCTURE-TEST", flank="TEST")
    warehouse_id = service.add_item("warehouse", "ССК-TEST")
    second_warehouse_id = service.add_item("warehouse", "ССК-TEST-2")
    flank_id = service.add_item("flank", "Фланг TEST")
    cell_id = service.add_item("cell", "Ячейка TEST")
    site_id = service.add_item("site", "Участок TEST")
    try:
        service.assign_block(block_id, warehouse_id, cell_id, site_id, flank_id)
        block = next(row for row in service.list_blocks() if row["id"] == block_id)
        assert block["flank"] == "Фланг TEST"
        assert block["flank_id"] == flank_id

        service.rename_item("flank", flank_id, "Фланг TEST-2")
        block = next(row for row in service.list_blocks() if row["id"] == block_id)
        assert block["flank"] == "Фланг TEST-2"
        assert block["warehouse_name"] == "ССК-TEST"
        assert block["cell_name"] == "Ячейка TEST"
        assert block["site_name"] == "Участок TEST"

        service.update_warehouse_parameters(
            warehouse_id, "Площадка TEST", 650.0
        )
        warehouse = next(
            row for row in service.list_items("warehouse")
            if row["id"] == warehouse_id
        )
        assert warehouse["location"] == "Площадка TEST"
        assert warehouse["capacity_m3"] == 650.0

        service.rename_item("cell", cell_id, "Ячейка TEST-2")
        with db.connect() as con:
            block = con.execute("SELECT cell, vl FROM blocks WHERE id=?", (block_id,)).fetchone()
        assert block == {"cell": "Ячейка TEST-2", "vl": ""}

        service.delete_item("site", site_id)
        with db.connect() as con:
            assert con.execute("SELECT site_id FROM blocks WHERE id=?", (block_id,)).fetchone()["site_id"] is None

        tank_id = service.add_tank("Ёмкость-TEST", warehouse_id, 300.0, 600)
        tank = next(row for row in service.list_tanks() if row["id"] == tank_id)
        assert tank["warehouse_id"] == warehouse_id
        assert tank["capacity_m3"] == 300.0
        with db.connect() as con:
            assert con.execute(
                "SELECT COUNT(*) AS n FROM tank_calibration WHERE tank_id=?",
                (tank_id,),
            ).fetchone()["n"] == 601
        service.rename_tank(tank_id, "Ёмкость-TEST-2")
        service.move_tank(tank_id, second_warehouse_id)
        service.update_tank_parameters(tank_id, 320.0, 620)
        tank = next(row for row in service.list_tanks() if row["id"] == tank_id)
        assert tank["name"] == "Ёмкость-TEST-2"
        assert tank["warehouse_id"] == second_warehouse_id
        assert tank["capacity_m3"] == 320.0
        assert tank["height_cm"] == 620
        service.delete_tank(tank_id)
        assert all(row["id"] != tank_id for row in service.list_tanks())

        service.set_block_collector_count(block_id, 3)
        assert len(service.list_block_collectors(block_id)) == 3
        geometry = '{"type":"Polygon","coordinates":[[[0,0],[1,0],[1,1],[0,0]]]}'
        service.set_coordinate_system("EPSG:4326")
        service.update_block_geometry(block_id, geometry)
        block = next(row for row in service.list_blocks() if row["id"] == block_id)
        assert block["shape_geojson"]
        with pytest.raises(Exception):
            service.update_block_geometry(block_id, '{"type":"Point"}')

        collector_id = service.list_block_collectors(block_id)[0]["id"]
        well_id = service.add_well(
            block_id, "STRUCTURE-VR-1", "VR", diameter_mm=160.0,
            filter_from_m=12.0, filter_to_m=24.0,
            coord_x=60.1, coord_y=55.2, coord_z=310.0,
            vr_pipeline_id=collector_id,
        )
        well = next(row for row in service.list_wells(block_id) if row["id"] == well_id)
        assert well["diameter_mm"] == 160.0
        assert well["filter_from_m"] == 12.0
        feature_collection = service.map_feature_collection()
        assert feature_collection["coordinate_system"] == "EPSG:4326"
        entities = {
            feature["properties"]["entity"]
            for feature in feature_collection["features"]
            if feature["properties"]["id"] in (block_id, well_id)
        }
        assert entities == {"block", "well"}
        service.delete_well(well_id)
        assert all(row["id"] != well_id for row in service.list_wells(block_id))
    finally:
        with db.connect() as con:
            con.execute(
                "DELETE FROM well_pipeline_connections WHERE well_id IN "
                "(SELECT id FROM wells WHERE block_id=?)", (block_id,)
            )
            con.execute("DELETE FROM wells WHERE block_id=?", (block_id,))
            con.execute("DELETE FROM acid_pipelines WHERE block_id=?", (block_id,))
            con.execute("DELETE FROM vr_pipelines WHERE block_id=?", (block_id,))
            con.execute("DELETE FROM blocks WHERE id=?", (block_id,))
            con.execute("DELETE FROM tank_calibration WHERE tank_id IN (SELECT id FROM acid_tanks WHERE name LIKE 'Ёмкость-TEST%')")
            con.execute("DELETE FROM acid_tanks WHERE name LIKE 'Ёмкость-TEST%'")
            con.execute("DELETE FROM acid_warehouses WHERE id=?", (warehouse_id,))
            con.execute("DELETE FROM acid_warehouses WHERE id=?", (second_warehouse_id,))
            con.execute("DELETE FROM vl_cells WHERE id=?", (cell_id,))
            con.execute("DELETE FROM production_sites WHERE id=?", (site_id,))
