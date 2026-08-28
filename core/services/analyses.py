from __future__ import annotations

from datetime import date

from core.db.dao import Database, ValidationError
from core.services.well_order import WellOrderService


class AnalysisService:
    """Historical metal analyses for blocks and individual PR wells."""

    def __init__(self, db: Database):
        self.db = db
        self.well_order = WellOrderService(db)

    def list_blocks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT id, block_no FROM blocks
                WHERE COALESCE(status,'active')='active'
                ORDER BY dashboard_order, block_no
                """
            ))

    def list_pr_wells(self, block_id: int) -> list[dict]:
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                SELECT id, well_no FROM wells
                WHERE block_id=? AND status='active'
                  AND COALESCE(NULLIF(current_mode,''),type)='PR'
                """,
                (block_id,),
            ))
        return self.well_order.sort_rows(rows, "analyses", int(block_id))

    def add_metal_analysis(
        self,
        analysis_date: str,
        block_id: int,
        metal_mg_l: float,
        well_id: int | None = None,
        sample_no: str = "",
        lab_name: str = "",
        note: str = "",
    ) -> int:
        return self.add_solution_analysis(
            analysis_date, block_id, metal_mg_l, None, well_id,
            sample_no, lab_name, note,
        )

    def add_solution_analysis(
        self,
        analysis_date: str,
        block_id: int,
        metal_mg_l: float | None,
        ph: float | None,
        well_id: int | None = None,
        sample_no: str = "",
        lab_name: str = "",
        note: str = "",
    ) -> int:
        try:
            date.fromisoformat(analysis_date)
        except ValueError as error:
            raise ValidationError("Некорректная дата анализа") from error
        if metal_mg_l is None and ph is None:
            raise ValidationError("Укажите содержание металла, pH или оба значения")
        if metal_mg_l is not None and metal_mg_l < 0:
            raise ValidationError("Содержание металла не может быть отрицательным")
        if ph is not None and not 0 <= ph <= 14:
            raise ValidationError("pH должен находиться в диапазоне от 0 до 14")
        with self.db.connect() as con:
            block = con.execute(
                "SELECT id FROM blocks WHERE id=?", (block_id,)
            ).fetchone()
            if not block:
                raise ValidationError("Блок не найден")
            if well_id is not None:
                well = con.execute(
                    """
                    SELECT id FROM wells WHERE id=? AND block_id=? AND status='active'
                      AND COALESCE(NULLIF(current_mode,''),type)='PR'
                    """,
                    (well_id, block_id),
                ).fetchone()
                if not well:
                    raise ValidationError("Выбранная скважина ПР не принадлежит блоку")
            cursor = con.execute(
                """
                INSERT INTO metal_analyses(
                    date,block_id,well_id,metal_mg_l,ph,sample_no,lab_name,note
                ) VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    analysis_date,
                    block_id,
                    well_id,
                    float(metal_mg_l) if metal_mg_l is not None else None,
                    float(ph) if ph is not None else None,
                    (sample_no or "").strip() or None,
                    (lab_name or "").strip() or None,
                    (note or "").strip() or None,
                ),
            )
            return int(cursor.lastrowid)

    def delete_metal_analysis(self, analysis_id: int) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM metal_analyses WHERE id=?", (analysis_id,))

    def history(
        self,
        block_id: int,
        well_id: int | None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict]:
        clauses = ["ma.block_id=?"]
        params: list[object] = [block_id]
        if well_id is None:
            clauses.append("ma.well_id IS NULL")
        else:
            clauses.append("ma.well_id=?")
            params.append(well_id)
        if date_from:
            clauses.append("substr(ma.date,1,10)>=?")
            params.append(date_from)
        if date_to:
            clauses.append("substr(ma.date,1,10)<=?")
            params.append(date_to)
        with self.db.connect() as con:
            return list(con.execute(
                f"""
                SELECT ma.id,substr(ma.date,1,10) AS date,ma.block_id,ma.well_id,
                       ma.metal_mg_l AS metal_mg_l,ma.ph,ma.sample_no,ma.lab_name,ma.note,
                       b.block_no,w.well_no
                FROM metal_analyses ma
                JOIN blocks b ON b.id=ma.block_id
                LEFT JOIN wells w ON w.id=ma.well_id
                WHERE {' AND '.join(clauses)}
                ORDER BY substr(ma.date,1,10) ASC,ma.id ASC
                """,
                params,
            ))

    def effective_for_well(self, report_date: str, block_id: int, well_id: int) -> dict | None:
        """Latest applicable record; a well record wins only if it is newer/equal."""
        with self.db.connect() as con:
            return con.execute(
                """
                SELECT id,substr(date,1,10) AS date,metal_mg_l AS metal_mg_l,well_id
                FROM metal_analyses
                WHERE block_id=? AND (well_id IS NULL OR well_id=?)
                  AND substr(date,1,10)<=?
                  AND metal_mg_l IS NOT NULL
                ORDER BY substr(date,1,10) DESC,
                         CASE WHEN well_id=? THEN 1 ELSE 0 END DESC,
                         id DESC
                LIMIT 1
                """,
                (block_id, well_id, report_date, well_id),
            ).fetchone()

    def effective_ph_for_well(self, report_date: str, block_id: int, well_id: int) -> dict | None:
        with self.db.connect() as con:
            return con.execute(
                """
                SELECT id,substr(date,1,10) AS date,ph,well_id
                FROM metal_analyses
                WHERE block_id=? AND (well_id IS NULL OR well_id=?)
                  AND substr(date,1,10)<=? AND ph IS NOT NULL
                ORDER BY substr(date,1,10) DESC,
                         CASE WHEN well_id=? THEN 1 ELSE 0 END DESC,
                         id DESC LIMIT 1
                """,
                (block_id, well_id, report_date, well_id),
            ).fetchone()
