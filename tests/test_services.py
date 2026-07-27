from __future__ import annotations
import pytest
from core.db.dao import Database
from core.services import ReadingsService, AcidService, ModeService
from core.models.readings import DailyReading

class TestReadingsService:
    @pytest.fixture
    def db(self): return Database()

    @pytest.fixture
    def service(self, db): return ReadingsService(db)

    def test_calculate_pr_volume(self, service):
        reading = DailyReading(
            id=None, date="2025-07-15", block_id=1, well_id=1,
            pr_counter_prev_eff=100.0, pr_counter_curr=150.0, pr_hours=10.0
        )
        assert service.calculate_pr_volume(reading) == 50.0

    def test_calculate_pr_volume_counter_reset(self, service):
        reading = DailyReading(
            id=None, date="2025-07-15", block_id=1, well_id=1,
            pr_counter_prev_eff=150.0, pr_counter_curr=50.0, pr_hours=10.0
        )
        assert service.calculate_pr_volume(reading) == 0.0

    def test_calculate_pr_rate(self, service):
        reading = DailyReading(
            id=None, date="2025-07-15", block_id=1, well_id=1,
            pr_counter_prev_eff=100.0, pr_counter_curr=150.0,
            pr_hours=10.0, pr_downtime_h=2.0
        )
        assert service.calculate_pr_rate(reading) == 6.25  # 50 / 8

    def test_calculate_pr_rate_no_operating_hours(self, service):
        reading = DailyReading(
            id=None, date="2025-07-15", block_id=1, well_id=1,
            pr_counter_prev_eff=100.0, pr_counter_curr=100.0,
            pr_hours=0.0, pr_downtime_h=0.0
        )
        assert service.calculate_pr_rate(reading) is None

    def test_calculate_injectivity(self, service):
        reading = DailyReading(
            id=None, date="2025-07-15", block_id=1, well_id=1,
            vr_volume_m3=100.0, vr_hours=8.0, vr_downtime_h=1.0
        )
        assert service.calculate_injectivity(reading) == 14.286  # округление 3 знака

    def test_validate_reading(self, service):
        reading = DailyReading(
            id=None, date="2025-07-15", block_id=1, well_id=1,
            pr_counter_prev_eff=100.0, pr_counter_curr=150.0,
            pr_hours=25.0, vr_hours=8.0
        )
        res = service.validate_reading(reading)
        assert not res["is_valid"]
        assert any("превышают 24" in e for e in res["errors"])

class TestAcidService:
    @pytest.fixture
    def db(self): return Database()

    @pytest.fixture
    def service(self, db): return AcidService(db)

    def test_calculate_vr_share_allocation(self, service, db):
        # Очищаем тестовые данные на эту дату
        with db.connect() as con:
            con.execute("DELETE FROM acid_levels WHERE date=?", ("2025-07-15",))
            con.execute("DELETE FROM daily_readings WHERE date=?", ("2025-07-15",))
            con.execute("DELETE FROM acid_distribution WHERE date=?", ("2025-07-15",))
            con.commit()
        
        b1 = db.create_block("B_TEST_ACID1", area_m2=1000.0)
        b2 = db.create_block("B_TEST_ACID2", area_m2=2000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        w2 = db.create_well(b2, "VR-1", "VR")

        db.insert_daily_reading({
            "date": "2025-07-15", "block_id": b1, "well_id": w1,
            "vr_volume_m3": 30.0, "vr_hours": 5.0
        })
        db.insert_daily_reading({
            "date": "2025-07-15", "block_id": b2, "well_id": w2,
            "vr_volume_m3": 70.0, "vr_hours": 7.0
        })

        tank_id = db.insert_tank("TEST-TANK", capacity_t=100.0)
        with db.connect() as con:
            warehouse_id = con.execute(
                "INSERT INTO acid_warehouses(name) VALUES ('TEST-ACID-WH')"
            ).lastrowid
            con.execute(
                "UPDATE blocks SET acid_warehouse_id=? WHERE id IN (?,?)",
                (warehouse_id, b1, b2),
            )
            con.execute(
                "UPDATE acid_tanks SET warehouse_id=? WHERE id=?",
                (warehouse_id, tank_id),
            )
            con.execute(
                """
                INSERT INTO acid_tank_density(date, tank_id, density_kg_m3)
                VALUES ('2025-07-15', ?, 1000.0)
                """,
                (tank_id,),
            )
            for number, (block_id, preliminary) in enumerate(((b1, 3.0), (b2, 7.0)), start=1):
                vr_pipeline = con.execute(
                    "INSERT INTO vr_pipelines(block_id,pipeline_no,name) VALUES (?,1,?)",
                    (block_id, f"TEST-ACID-VR-{number}"),
                ).lastrowid
                acid_pipeline = con.execute(
                    """
                    INSERT INTO acid_pipelines(block_id,pipeline_no,vr_pipeline_id,name)
                    VALUES (?,1,?,?)
                    """,
                    (block_id, vr_pipeline, f"TEST-ACID-K-{number}"),
                ).lastrowid
                con.execute(
                    """
                    INSERT INTO acid_pipeline_readings(
                        date,acid_pipeline_id,counter_prev_eff,counter_curr,volume_m3
                    ) VALUES (?,?,0,?,?)
                    """,
                    ("2025-07-15", acid_pipeline, preliminary, preliminary),
                )
        db.insert_acid_level({
            "date": "2025-07-15", "tank_id": tank_id,
            "level_begin_t": 100.0, "level_end_t": 90.0,
            "receipts_t": 0.0, "transfers_in_t": 0.0,
            "transfers_out_t": 0.0, "adjustments_t": 0.0
        })

        alloc = service.calculate_vr_share_allocation("2025-07-15")
        assert alloc["status"] == "allocated"
        assert alloc["warehouse_consumption_t"] == 10.0
        assert alloc["total_preliminary_t"] == 10.0
        by_block = {b["block_id"]: b["acid_tons"] for b in alloc["blocks"]}
        assert round(by_block[b1], 3) == 3.0
        assert round(by_block[b2], 3) == 7.0
        assert round(sum(by_block.values()), 3) == alloc["warehouse_consumption_t"]

        # Если все текущие кислотные счётчики пусты, закрытие всё равно возможно:
        # используются последние известные доли, а килограммовый остаток отдаётся
        # последнему блоку, чтобы склад и блоки совпали точно.
        assert service.store_acid_allocation("2025-07-15", alloc)
        db.insert_acid_level({
            "date": "2025-07-16", "tank_id": tank_id,
            "level_begin_t": 90.0, "level_end_t": 79.999,
            "receipts_t": 0.0, "transfers_in_t": 0.0,
            "transfers_out_t": 0.0, "adjustments_t": 0.0,
        })
        fallback = service.calculate_vr_share_allocation("2025-07-16")
        assert fallback["status"] == "allocated"
        assert fallback["used_previous_shares_fallback"] is True
        assert round(sum(row["acid_tons"] for row in fallback["blocks"]), 3) == 10.001

        # ЦППР вычитается из баланса до распределения по блокам.
        # Qобщ хранится и пересчитывается в тонны, но результат не меняет.
        service.set_cppr_supplier(warehouse_id)
        assert service.validate_cppr_consumption("2025-07-15")[0][
            "type"
        ] == "missing_cppr_consumption"
        service.upsert_warehouse_control(
            "2025-07-14", warehouse_id, 100.0, 0.0
        )
        service.upsert_warehouse_control(
            "2025-07-15", warehouse_id, 105.0, 2.0
        )
        controlled = service.calculate_vr_share_allocation("2025-07-15")
        assert controlled["warehouse_consumption_t"] == 10.0
        assert controlled["cppr_consumption_t"] == 2.0
        assert controlled["polygon_consumption_t"] == 8.0
        assert round(sum(row["acid_tons"] for row in controlled["blocks"]), 3) == 8.0
        assert service.store_acid_allocation("2025-07-15", controlled)
        control = {
            row["warehouse_id"]: row
            for row in service.warehouse_control_sheet("2025-07-15")
        }[warehouse_id]
        assert control["q_total_volume_m3"] == 5.0
        assert control["q_total_consumption_t"] == 5.0
        assert control["q_total_delta_t"] == -3.0
        history = service.cppr_history("2025-07-01", "2025-07-31")
        assert len(history) == 2
        assert history[0]["warehouse_id"] == warehouse_id
        assert history[0]["cppr_consumption_t"] == 2.0
        assert history[1]["cppr_consumption_t"] == 0.0
        assert service.cppr_history_bounds() == ("2025-07-14", "2025-07-15")
        assert service.cppr_history("2025-08-01", "2025-08-31") == []
        stock = service.warehouse_stock_history("2025-07-15", "2025-07-15")
        stock_row = next(row for row in stock if row["warehouse_id"] == warehouse_id)
        assert stock_row["previous_balance_t"] == 100.0
        assert stock_row["receipt_t"] == 0.0
        assert stock_row["consumption_t"] == 10.0
        assert stock_row["current_balance_t"] == 90.0
        consumers = service.acid_consumers_history("2025-07-15", "2025-07-15")
        warehouse_consumers = [
            row for row in consumers if row["warehouse_id"] == warehouse_id
        ]
        assert round(
            sum(float(row["consumption_t"]) for row in warehouse_consumers), 3
        ) == 10.0
        assert any(row["consumer_type"] == "ЦППР" for row in warehouse_consumers)
        block_consumers = [
            row for row in warehouse_consumers if row["consumer_type"] == "Блок"
        ]
        assert all(row["consumer_id"] is not None for row in block_consumers)
        report_block_ids = {row["id"] for row in service.acid_report_blocks()}
        assert {b1, b2}.issubset(report_block_ids)
        with pytest.raises(ValueError):
            service.cppr_history("2025-08-02", "2025-08-01")
        service.set_cppr_supplier(None)
        with db.connect() as con:
            con.execute(
                "DELETE FROM acid_warehouse_daily_control WHERE warehouse_id=?",
                (warehouse_id,),
            )

class TestModeService:
    @pytest.fixture
    def db(self): return Database()

    @pytest.fixture
    def service(self, db): return ModeService(db)

    def test_add_well_mode_interval(self, service, db):
        b1 = db.create_block("B_TEST_MODE_1", area_m2=1000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        assert service.add_well_mode_interval(w1, "VR", "2025-07-01", "2025-07-31", "Тест")
        assert service.get_well_mode_on_date(w1, "2025-07-15") == "VR"

    def test_get_well_mode_on_date_default(self, service, db):
        b1 = db.create_block("B_TEST_MODE_DEF_1", area_m2=1000.0)
        w1 = db.create_well(b1, "VR-1", "VR")
        assert service.get_well_mode_on_date(w1, "2025-07-15") == "VR"

    def test_mode_history(self, service, db):
        b1 = db.create_block("B_TEST_HISTORY_1", area_m2=1000.0)
        w1 = db.create_well(b1, "PR-1", "PR")
        service.add_well_mode_interval(w1, "PR", "2025-06-01", "2025-06-30")
        service.add_well_mode_interval(w1, "VR", "2025-07-01", "2025-07-31")
        hist = service.get_well_mode_history(w1)
        assert len(hist) == 2
        assert hist[0]["mode"] == "VR"
        assert hist[1]["mode"] == "PR" 
