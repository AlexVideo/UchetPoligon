import pytest

from core.db.dao import Database
from core.services.analyses import AnalysisService


def test_block_and_well_analysis_history_and_effective_value():
    db = Database()
    service = AnalysisService(db)
    block = db.create_block("ANALYSIS-BLOCK")
    well = db.create_well(block, "ANALYSIS-PR", "PR")
    other_block = db.create_block("ANALYSIS-OTHER")
    other_well = db.create_well(other_block, "ANALYSIS-OTHER-PR", "PR")

    block_analysis = service.add_metal_analysis("2026-01-01", block, 190.0)
    well_analysis = service.add_metal_analysis(
        "2026-01-05", block, 210.0, well, "P-1", "Лаборатория", "Повтор"
    )
    assert service.effective_for_well("2026-01-03", block, well)["metal_mg_l"] == 190.0
    assert service.effective_for_well("2026-01-06", block, well)["metal_mg_l"] == 210.0

    latest_block_analysis = service.add_metal_analysis("2026-01-10", block, 180.0)
    assert service.effective_for_well("2026-01-11", block, well)["metal_mg_l"] == 180.0
    assert [row["id"] for row in service.history(block, None)] == [
        block_analysis, latest_block_analysis
    ]
    well_rows = service.history(block, well)
    assert [row["id"] for row in well_rows] == [well_analysis]
    assert well_rows[0]["sample_no"] == "P-1"

    ph_analysis = service.add_solution_analysis(
        "2026-01-12", block, None, 2.35, well
    )
    assert service.effective_for_well("2026-01-13", block, well)["metal_mg_l"] == 180.0
    assert service.effective_ph_for_well("2026-01-13", block, well)["ph"] == 2.35
    assert service.history(block, well)[-1]["id"] == ph_analysis

    with pytest.raises(Exception):
        service.add_metal_analysis("2026-01-12", block, 200.0, other_well)

    service.delete_metal_analysis(well_analysis)
    assert [row["id"] for row in service.history(block, well)] == [ph_analysis]
