from core.db.dao import Database
from core.services.acid import AcidService
import pytest


def test_delivery_is_assigned_to_warehouse_and_balance_uses_all_tanks():
    db = Database()
    service = AcidService(db)
    day = "2026-05-20"
    with db.connect() as con:
        warehouse_id = con.execute(
            "INSERT INTO acid_warehouses(name) VALUES ('WH-BALANCE-TEST')"
        ).lastrowid
    tank_1 = db.insert_tank("WH-BALANCE-T1", 500)
    tank_2 = db.insert_tank("WH-BALANCE-T2", 500)
    with db.connect() as con:
        con.execute(
            "UPDATE acid_tanks SET warehouse_id=? WHERE id IN (?,?)",
            (warehouse_id, tank_1, tank_2),
        )
    try:
        service.upsert_level(day, tank_1, 100, 90, recalculate=False)
        assert service.recalculate_and_store(day)["status"] == "incomplete_levels"
        service.upsert_level(day, tank_2, 200, 180, recalculate=False)
        delivery_id = service.add_delivery(
            day,
            vehicle_plate="А001АА96",
            ttn_number="ТТН-TEST",
            mass_t=5.0,
            warehouse_id=warehouse_id,
        )
        delivery = service.list_deliveries(day, warehouse_id)[0]
        assert delivery["id"] == delivery_id
        assert delivery["warehouse_id"] == warehouse_id
        assert delivery["mass_t"] == 5.0
        assert service.validate_acid_levels(day) == []
        # 100 + 200 + 5 - 90 - 180 = 35 т.
        assert service.calculate_warehouse_consumptions(day)[warehouse_id] == 35.0
    finally:
        with db.connect() as con:
            con.execute("DELETE FROM acid_truck_deliveries WHERE warehouse_id=?", (warehouse_id,))
            con.execute("DELETE FROM acid_levels WHERE tank_id IN (?,?)", (tank_1, tank_2))
            con.execute("DELETE FROM acid_tanks WHERE id IN (?,?)", (tank_1, tank_2))
            con.execute("DELETE FROM acid_warehouses WHERE id=?", (warehouse_id,))
            con.execute("DELETE FROM acid_day_status WHERE date=?", (day,))


def test_level_cm_uses_calibration_density_and_previous_midnight_reading():
    db = Database()
    service = AcidService(db)
    with db.connect() as con:
        warehouse_id = con.execute(
            "INSERT INTO acid_warehouses(name) VALUES ('WH-CALIBRATION-TEST')"
        ).lastrowid
    tank_id = db.insert_tank("WH-CALIBRATION-T1", 546, height_cm=600)
    with db.connect() as con:
        con.execute(
            "UPDATE acid_tanks SET warehouse_id=? WHERE id=?", (warehouse_id, tank_id)
        )
    try:
        service.generate_cylindrical_calibration(tank_id, 600, 300.0)
        assert service.calibrated_volume(tank_id, 300) == 150.0
        assert service.calibrated_volume(tank_id, 600) == 300.0
        service.upsert_level_cm("2026-05-20", tank_id, 300, 1800.0, recalculate=False)
        service.upsert_level_cm("2026-05-21", tank_id, 400, 1820.0, recalculate=False)
        with db.connect() as con:
            first = con.execute(
                "SELECT * FROM acid_levels WHERE date='2026-05-20' AND tank_id=?",
                (tank_id,),
            ).fetchone()
            second = con.execute(
                "SELECT * FROM acid_levels WHERE date='2026-05-21' AND tank_id=?",
                (tank_id,),
            ).fetchone()
        assert first["reading_time"] == "00:00"
        assert first["level_end_m3"] == 150.0
        assert first["level_end_t"] == 270.0
        assert second["level_begin_cm"] == 300
        assert second["level_begin_t"] == 270.0
        assert second["level_end_m3"] == 200.0
        assert second["level_end_t"] == 364.0
    finally:
        with db.connect() as con:
            con.execute("DELETE FROM acid_levels WHERE tank_id=?", (tank_id,))
            con.execute("DELETE FROM tank_calibration WHERE tank_id=?", (tank_id,))
            con.execute("DELETE FROM acid_tanks WHERE id=?", (tank_id,))
            con.execute("DELETE FROM acid_warehouses WHERE id=?", (warehouse_id,))


def test_calibration_requires_exact_centimetre_row():
    db = Database()
    service = AcidService(db)
    tank_id = db.insert_tank("WH-EXACT-CALIBRATION", 20, height_cm=10)
    try:
        service.replace_calibration(tank_id, [(0, 0.0), (10, 5.0)])
        assert service.calibrated_volume(tank_id, 10) == 5.0
        with pytest.raises(ValueError, match="градуировочной таблице"):
            service.calibrated_volume(tank_id, 5)
    finally:
        with db.connect() as con:
            con.execute("DELETE FROM tank_calibration WHERE tank_id=?", (tank_id,))
            con.execute("DELETE FROM acid_tanks WHERE id=?", (tank_id,))


def test_warehouse_density_is_volume_weighted_from_each_tank():
    db = Database()
    service = AcidService(db)
    day = "2026-05-22"
    with db.connect() as con:
        warehouse_id = con.execute(
            "INSERT INTO acid_warehouses(name) VALUES ('WH-WEIGHTED-DENSITY')"
        ).lastrowid
    first = db.insert_tank("WH-WEIGHTED-T1", 500)
    second = db.insert_tank("WH-WEIGHTED-T2", 500)
    with db.connect() as con:
        con.execute(
            "UPDATE acid_tanks SET warehouse_id=? WHERE id IN (?,?)",
            (warehouse_id, first, second),
        )
        con.executemany(
            """
            INSERT INTO acid_tank_density(date,tank_id,density_kg_m3)
            VALUES (?,?,?)
            """,
            ((day, first, 1800.0), (day, second, 1840.0)),
        )
        con.executemany(
            """
            INSERT INTO acid_levels(
                date,tank_id,level_begin_t,level_end_t,
                level_begin_m3,level_end_m3,density_t_per_m3
            ) VALUES (?,?,?,?,?,?,?)
            """,
            (
                (day, first, 180.0, 180.0, 100.0, 100.0, 1.8),
                (day, second, 552.0, 552.0, 300.0, 300.0, 1.84),
            ),
        )
    assert service.warehouse_effective_densities(day)[warehouse_id] == 1830.0
    with db.connect() as con:
        con.execute("DELETE FROM acid_levels WHERE tank_id IN (?,?)", (first, second))
        con.execute(
            "DELETE FROM acid_tank_density WHERE tank_id IN (?,?)", (first, second)
        )
        con.execute("DELETE FROM acid_tanks WHERE id IN (?,?)", (first, second))
        con.execute("DELETE FROM acid_warehouses WHERE id=?", (warehouse_id,))
