from core.db.dao import Database
from core.db.migrate import run_all
from core.models.balance import BalanceWell
from core.services.balance import (
    BalanceCalculator,
    BalanceService,
    INFLUENCE_MODELS,
    _apply_acceptable_tolerance,
    influence_weight,
)
from core.models.balance import BalanceScenarioResult
from adapters.reporting.balance import BalanceScenarioExporter


def _well(
    item_id: int,
    number: str,
    kind: str,
    x: float,
    y: float,
    fact: float,
    limit: float | None = None,
) -> BalanceWell:
    return BalanceWell(
        id=item_id,
        well_no=number,
        kind=kind,
        x=x,
        y=y,
        fact_m3h=fact,
        max_current_m3h=limit,
    )


def test_influence_models_have_hard_radius_and_distance_decay():
    for model in INFLUENCE_MODELS:
        near = influence_weight(10, 100, model)
        far = influence_weight(70, 100, model)
        assert near > far > 0
        assert influence_weight(100, 100, model) == 0
        assert influence_weight(101, 100, model) == 0


def test_forward_balance_is_exact_to_one_decimal_and_respects_limit():
    pumps = [
        _well(1, "ПР-1", "PR", 0, 0, 10.0),
        _well(2, "ПР-2", "PR", 100, 0, 10.0),
    ]
    injectors = [
        _well(11, "ВР-1", "VR", 0, 10, 7.0, limit=5.0),
        _well(12, "ВР-2", "VR", 100, 10, 13.0),
    ]
    result = BalanceCalculator(pumps, injectors, 150, 1.0).forward(
        "smoothstep", None
    )
    assert result.status == "ok"
    assert result.total_pump_m3h == 20.0
    assert result.total_injection_m3h == 20.0
    assert all(row["coverage_percent"] == 100.0 for row in result.pumps)
    by_id = {row["id"]: row for row in result.injectors}
    assert by_id[11]["calculated_m3h"] <= 5.0


def test_nearer_injector_contributes_more_in_every_influence_model():
    pumps = [_well(1, "ПР-1", "PR", 0, 0, 10.0)]
    injectors = [
        _well(11, "ВР-ближняя", "VR", 10, 0, 5.0),
        _well(12, "ВР-дальняя", "VR", 80, 0, 5.0),
    ]
    calculator = BalanceCalculator(pumps, injectors, 100, 1.0)
    for model in INFLUENCE_MODELS:
        result = calculator.forward(model, None)
        flow = {row["injector_id"]: row["flow_m3h"] for row in result.links}
        assert flow[11] > flow[12]


def test_forward_reports_infeasible_instead_of_partial_regulation():
    pumps = [_well(1, "ПР-1", "PR", 0, 0, 10.0)]
    injectors = [_well(11, "ВР-1", "VR", 10, 0, 5.0, limit=5.0)]
    result = BalanceCalculator(pumps, injectors, 100, 1.0).forward("linear", None)
    assert result.status == "infeasible"
    assert result.deficit_m3h == 5.0
    assert result.pumps[0]["coverage_percent"] == 50.0


def test_warning_identifies_well_by_block_and_number():
    pump = BalanceWell(
        id=1, well_no="018", kind="PR", x=0, y=0,
        fact_m3h=7.0, block_no="1-16-1-3",
    )
    result = BalanceCalculator([pump], [], 100, 1.0).forward("linear", None)
    assert any(
        "ПР 1-16-1-3 / 018" in warning for warning in result.warnings
    )


def test_all_nine_scenarios_are_created_and_exact_for_feasible_case():
    pumps = [
        _well(1, "ПР-1", "PR", 0, 0, 5.0),
        _well(2, "ПР-2", "PR", 100, 0, 5.0),
    ]
    injectors = [
        _well(11, "ВР-1", "VR", 0, 10, 5.0),
        _well(12, "ВР-2", "VR", 100, 10, 5.0),
    ]
    results = BalanceCalculator(pumps, injectors, 150, 1.0).all_scenarios(6.0)
    assert len(results) == 9
    assert len({result.key for result in results}) == 9
    assert all(result.status == "ok" for result in results)
    assert all(
        pump["coverage_percent"] == 100.0
        for result in results
        for pump in result.pumps
    )


def test_reverse_adjusts_debits_by_tenths_for_exact_balance_coefficient():
    pumps = [
        _well(1, "ПР-1", "PR", 0, 0, 5.0),
        _well(2, "ПР-2", "PR", 100, 0, 5.0),
    ]
    injectors = [
        _well(11, "ВР-1", "VR", 0, 10, 5.1),
        _well(12, "ВР-2", "VR", 100, 10, 5.2),
    ]
    result = BalanceCalculator(pumps, injectors, 150, 1.03).reverse("linear")
    assert result.status == "ok"
    assert result.total_injection_m3h == 10.3
    assert all(row["coverage_percent"] == 100.0 for row in result.pumps)


def test_pump_limit_is_used_in_forward_uniform_and_reverse_scenarios():
    pumps = [_well(1, "ПР-1", "PR", 0, 0, 10.0, limit=6.0)]
    injectors = [_well(11, "ВР-1", "VR", 10, 0, 8.0)]
    calculator = BalanceCalculator(pumps, injectors, 100, 1.0)

    forward = calculator.forward("linear", None)
    assert forward.status == "ok"
    assert forward.pumps[0]["debit_m3h"] == 6.0
    assert forward.pumps[0]["coverage_percent"] == 100.0
    assert forward.pumps[0]["at_limit"] is True

    uniform = calculator.forward("linear", 8.0)
    assert uniform.pumps[0]["debit_m3h"] == 6.0
    assert uniform.pumps[0]["coverage_percent"] == 100.0

    reverse = calculator.reverse("linear")
    assert reverse.status == "infeasible"
    assert reverse.pumps[0]["debit_m3h"] == 6.0
    assert reverse.pumps[0]["coverage_percent"] == 100.0
    assert reverse.unused_injection_m3h == 2.0


def test_small_per_well_and_total_deviation_is_acceptable():
    result = BalanceScenarioResult(
        key="reverse_smoothstep",
        title="Допустимый пример",
        direction="reverse",
        influence_model="smoothstep",
        status="infeasible",
        message="",
        deficit_m3h=0.4,
        unused_injection_m3h=0.4,
        pumps=[
            {
                "required_injection_m3h": 8.9,
                "supplied_m3h": 8.7,
                "coverage_percent": 97.8,
            },
            {
                "required_injection_m3h": 9.2,
                "supplied_m3h": 9.1,
                "coverage_percent": 98.9,
            },
        ],
    )
    _apply_acceptable_tolerance(result)
    assert result.status == "acceptable"
    assert "допустимом отклонении" in result.message


def test_service_uses_latest_approved_day_and_persists_current_limit(tmp_path):
    path = tmp_path / "balance.db"
    run_all(path)
    db = Database(str(path))
    with db.connect() as con:
        block = con.execute(
            "INSERT INTO blocks(block_no,status) VALUES ('Б-1','active')"
        ).lastrowid
        pump = con.execute(
            """
            INSERT INTO wells(
                block_id,well_no,type,current_mode,coord_x,coord_y,status
            ) VALUES (?,'ПР-1','PR','PR',0,0,'active')
            """,
            (block,),
        ).lastrowid
        injector = con.execute(
            """
            INSERT INTO wells(
                block_id,well_no,type,current_mode,coord_x,coord_y,status
            ) VALUES (?,'ВР-1','VR','VR',10,0,'active')
            """,
            (block,),
        ).lastrowid
        for day, status in (
            ("2026-07-20", "approved"),
            ("2026-07-21", "draft"),
        ):
            con.execute(
                "INSERT INTO daily_summaries(date,status) VALUES (?,?)",
                (day, status),
            )
        con.execute(
            """
            INSERT INTO daily_readings(
                date,block_id,well_id,daily_pr_debit_m3h,status
            ) VALUES ('2026-07-20',?,?,7.1,'approved')
            """,
            (block, pump),
        )
        con.execute(
            """
            INSERT INTO daily_readings(
                date,block_id,well_id,daily_vr_injectivity_m3h,status
            ) VALUES ('2026-07-20',?,?,7.3,'approved')
            """,
            (block, injector),
        )
    service = BalanceService(db)
    assert service.latest_closed_date() == "2026-07-20"
    data = service.load_wells()
    assert data["pumps"][0].fact_m3h == 7.1
    assert data["injectors"][0].fact_m3h == 7.3
    service.save_limit(injector, 4.26)
    assert service.load_wells()["injectors"][0].max_current_m3h == 4.3
    service.save_limit(injector, None)
    assert service.load_wells()["injectors"][0].max_current_m3h is None
    service.save_pump_limit(pump, 6.14)
    assert service.load_wells()["pumps"][0].max_current_m3h == 6.1
    service.save_pump_limit(pump, None)
    assert service.load_wells()["pumps"][0].max_current_m3h is None


def test_excel_export_contains_selected_scenario_tables(tmp_path):
    from openpyxl import load_workbook

    pumps = [_well(1, "ПР-1", "PR", 0, 0, 5.0)]
    injectors = [_well(11, "ВР-1", "VR", 10, 0, 5.0)]
    result = BalanceCalculator(pumps, injectors, 100, 1.0).forward(
        "linear", None
    )
    path = tmp_path / "selected_scenario.xlsx"
    BalanceScenarioExporter().export(
        path, "2026-07-21", result, 100.0, 1.0, 7.0
    )
    workbook = load_workbook(path, data_only=False)
    assert workbook.sheetnames == [
        "Сводка", "Откачные", "Закачные", "Распределение"
    ]
    assert workbook["Сводка"]["B3"].value == result.title
    assert workbook["Сводка"]["B6"].value.date().isoformat() == "2026-07-21"
    assert workbook["Откачные"]["E4"].value == 5.0
    assert workbook["Откачные"]["H4"].number_format == "0.0%"
    assert workbook["Закачные"]["F4"].value == 5.0
    assert workbook["Распределение"]["F4"].value > 0
    assert workbook["Распределение"]["G4"].value == 5.0
    assert workbook["Откачные"].freeze_panes == "A4"


def test_service_calculates_only_requested_scenario(tmp_path):
    path = tmp_path / "one_scenario.db"
    run_all(path)
    db = Database(str(path))
    with db.connect() as con:
        block = con.execute(
            "INSERT INTO blocks(block_no,status) VALUES ('Б-1','active')"
        ).lastrowid
        pump = con.execute(
            """
            INSERT INTO wells(
                block_id,well_no,type,current_mode,coord_x,coord_y,status
            ) VALUES (?,'ПР-1','PR','PR',0,0,'active')
            """,
            (block,),
        ).lastrowid
        injector = con.execute(
            """
            INSERT INTO wells(
                block_id,well_no,type,current_mode,coord_x,coord_y,status
            ) VALUES (?,'ВР-1','VR','VR',10,0,'active')
            """,
            (block,),
        ).lastrowid
        con.execute(
            "INSERT INTO daily_summaries(date,status) VALUES ('2026-07-21','approved')"
        )
        con.execute(
            """
            INSERT INTO daily_readings(
                date,block_id,well_id,daily_pr_debit_m3h,status
            ) VALUES ('2026-07-21',?,?,5.0,'approved')
            """,
            (block, pump),
        )
        con.execute(
            """
            INSERT INTO daily_readings(
                date,block_id,well_id,daily_vr_injectivity_m3h,status
            ) VALUES ('2026-07-21',?,?,5.0,'approved')
            """,
            (block, injector),
        )
    data, result = BalanceService(db).calculate_one(
        "uniform_smoothstep", 100.0, 1.0, 6.0
    )
    assert data["date"] == "2026-07-21"
    assert result.key == "uniform_smoothstep"
    assert result.pumps[0]["debit_m3h"] == 6.0
