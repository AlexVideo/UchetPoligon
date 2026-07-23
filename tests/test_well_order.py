from core.db.dao import Database
from core.db.migrate import run_all
from core.services.well_order import WellOrderService, natural_well_key


def test_default_numeric_sort_ignores_text_signs_and_leading_zeroes():
    names = ["скв-010", "02", "ВР-1", "0003", "скв. 11"]
    assert sorted(names, key=natural_well_key) == ["ВР-1", "02", "0003", "скв-010", "скв. 11"]


def test_pr_before_vr_and_independent_persistent_order(tmp_path):
    path = tmp_path / "order.db"
    run_all(path)
    db = Database(str(path))
    with db.connect() as con:
        block_id = con.execute("INSERT INTO blocks(block_no) VALUES ('B')").lastrowid
        pr2 = con.execute("INSERT INTO wells(block_id,well_no,type) VALUES (?,'002','PR')", (block_id,)).lastrowid
        pr10 = con.execute("INSERT INTO wells(block_id,well_no,type) VALUES (?,'010','PR')", (block_id,)).lastrowid
        vr1 = con.execute("INSERT INTO wells(block_id,well_no,type) VALUES (?,'VR-1','VR')", (block_id,)).lastrowid
        vr3 = con.execute("INSERT INTO wells(block_id,well_no,type) VALUES (?,'VR-3','VR')", (block_id,)).lastrowid
    service = WellOrderService(db)
    service.save("dropdowns_pr", block_id, [pr10, pr2])
    service.save("dropdowns_vr", block_id, [vr3, vr1])
    rows = service.list_wells(block_id, "dropdowns_pr")
    mixed = service.sort_mixed_rows(rows, block_id)
    assert [row["id"] for row in mixed] == [pr10, pr2, vr3, vr1]
    assert [row["id"] for row in WellOrderService(db).sort_mixed_rows(rows, block_id)] == [pr10, pr2, vr3, vr1]
