from __future__ import annotations

from core.db.dao import Database
from core.db.migrate import run_all
from core.services.diagnostics import DiagnosticService
from adapters.reporting.diagnostics import DiagnosticExporter
from openpyxl import load_workbook


def _database(tmp_path, *, well_analysis: bool, injector_fact: float) -> Database:
    path = tmp_path / "diagnostics.db"
    run_all(path)
    db = Database(str(path))
    day = "2099-01-01"
    with db.connect() as con:
        block_id = con.execute(
            "INSERT INTO blocks(block_no) VALUES ('D-01') RETURNING id"
        ).fetchone()["id"]
        pump_id = con.execute(
            """
            INSERT INTO wells(block_id,well_no,type,current_mode,coord_x,coord_y)
            VALUES (?,?,?,?,?,?) RETURNING id
            """,
            (block_id, "PR-1", "PR", "PR", 0.0, 0.0),
        ).fetchone()["id"]
        injector_id = con.execute(
            """
            INSERT INTO wells(block_id,well_no,type,current_mode,coord_x,coord_y)
            VALUES (?,?,?,?,?,?) RETURNING id
            """,
            (block_id, "VR-1", "VR", "VR", 10.0, 0.0),
        ).fetchone()["id"]
        con.execute(
            "INSERT INTO daily_summaries(date,status) VALUES (?, 'approved')", (day,)
        )
        con.execute(
            """
            INSERT INTO daily_readings(
                date,block_id,well_id,daily_pr_debit_m3h,status
            ) VALUES (?,?,?,?, 'approved')
            """,
            (day, block_id, pump_id, 5.0),
        )
        con.execute(
            """
            INSERT INTO daily_readings(
                date,block_id,well_id,daily_vr_injectivity_m3h,status
            ) VALUES (?,?,?,?, 'approved')
            """,
            (day, block_id, injector_id, injector_fact),
        )
        for well_id, well_type in ((pump_id, "PR"), (injector_id, "VR")):
            con.execute(
                """
                INSERT INTO daily_well_regulations(
                    date,block_id,well_id,well_type,target_m3h,source_effective_date
                ) VALUES (?,?,?,?,?,?)
                """,
                (day, block_id, well_id, well_type, 10.0, day),
            )
        con.execute(
            """
            INSERT INTO metal_analyses(date,block_id,well_id,metal_mg_l)
            VALUES (?,?,?,?)
            """,
            (day, block_id, pump_id if well_analysis else None, 200.0),
        )
    return db


def test_diagnostic_detects_pump_problem_and_calculates_metal_loss(tmp_path):
    service = DiagnosticService(
        _database(tmp_path, well_analysis=True, injector_fact=10.0)
    )

    result = service.calculate("forward_linear", 100.0, 1.0, 7.0)

    pump = result.pumps[0]
    assert pump["coverage_percent"] == 100.0
    assert pump["diagnosis"] == "Вероятная проблема ПР"
    assert pump["lost_debit_m3h"] == 5.0
    assert pump["lost_metal_kg_day"] == 24.0
    recommendation = result.recommendations[0]
    assert recommendation["kind"] == "PR"
    assert recommendation["recoverable_metal_kg_day"] == 24.0


def test_diagnostic_recommends_injector_and_warns_about_block_analysis(tmp_path):
    service = DiagnosticService(
        _database(tmp_path, well_analysis=False, injector_fact=5.0)
    )

    result = service.calculate("forward_linear", 100.0, 1.0, 7.0)

    pump = result.pumps[0]
    assert pump["analysis_source"] == "block"
    assert "использован анализ блока" in pump["analysis_warning"]
    assert pump["diagnosis"] == "Недостаточная обеспеченность"
    recommendation = next(row for row in result.recommendations if row["kind"] == "VR")
    assert recommendation["block_no"] == "D-01"
    assert recommendation["well_no"] == "VR-1"
    assert recommendation["recoverable_metal_kg_day"] == 24.0
    assert recommendation["affected_pumps"] == [{
        "block_no": "D-01",
        "well_no": "PR-1",
        "recoverable_debit_m3h": 5.0,
        "recoverable_metal_kg_day": 24.0,
    }]

    path = DiagnosticExporter().export(tmp_path / "diagnostics.xlsx", result)
    workbook = load_workbook(path, read_only=True)
    assert workbook.sheetnames == ["Сводка", "Рекомендации РВР"]
    rvr_values = list(workbook["Рекомендации РВР"].values)
    assert any("D-01 / PR-1" in str(value) for row in rvr_values for value in row)


def test_injector_recommendation_excludes_unrecoverable_excess(tmp_path):
    db = _database(tmp_path, well_analysis=True, injector_fact=5.0)
    with db.connect() as con:
        con.execute(
            """
            UPDATE daily_well_regulations SET target_m3h=5.3
            WHERE well_type='PR'
            """
        )

    result = DiagnosticService(db).calculate(
        "forward_linear", 100.0, 1.0, 7.0
    )

    recommendation = next(row for row in result.recommendations if row["kind"] == "VR")
    assert recommendation["current_m3h"] == 5.0
    assert recommendation["target_m3h"] == 5.3
    assert recommendation["calculation_ceiling_m3h"] == 10.0
    assert recommendation["excess_avoided_m3h"] == 4.7
    assert recommendation["recoverable_debit_m3h"] == 0.3
    assert "Не увеличивать приёмистость выше 5.3" in recommendation["warning"]
