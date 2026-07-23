from __future__ import annotations

from core.db.dao import Database, ValidationError
from core.services.well_order import WellOrderService


class RegulationService:
    """История регламентов и их зафиксированные суточные значения."""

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

    def is_approved(self, day: str) -> bool:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT status FROM daily_summaries WHERE date=?", (day,)
            ).fetchone()
        return bool(row and row["status"] == "approved")

    def ensure_day(self, day: str, block_id: int | None = None) -> None:
        block_clause = "AND w.block_id=?" if block_id is not None else ""
        collector_clause = "AND ap.block_id=?" if block_id is not None else ""
        well_params = (day, day, block_id) if block_id is not None else (day, day)
        collector_params = (day, day, block_id) if block_id is not None else (day, day)
        with self.db.connect() as con:
            con.execute(
                """
                INSERT INTO well_regulation_history(effective_date, well_id, target_m3h)
                SELECT ?, w.id,
                       CASE WHEN COALESCE(NULLIF(w.current_mode,''), w.type)='VR'
                            THEN 4.0 ELSE 7.0 END
                FROM wells w
                WHERE w.status='active'
                  AND COALESCE(NULLIF(w.current_mode,''), w.type) IN ('VR','PR')
                  AND NOT EXISTS(
                    SELECT 1 FROM well_regulation_history wr WHERE wr.well_id=w.id
                  )
                """,
                (day,),
            )
            con.execute(
                """
                INSERT INTO collector_regulation_history(
                    effective_date, acid_pipeline_id, target_gpl
                )
                SELECT ?, ap.id, COALESCE(ap.regulation_acidity_gpl, 0)
                FROM acid_pipelines ap
                WHERE ap.is_active=1 AND NOT EXISTS(
                    SELECT 1 FROM collector_regulation_history cr
                    WHERE cr.acid_pipeline_id=ap.id
                )
                """,
                (day,),
            )
            con.execute(
                f"""
                INSERT OR IGNORE INTO daily_well_regulations(
                    date, block_id, well_id, well_type, target_m3h,
                    source_effective_date
                )
                SELECT ?, w.block_id, w.id,
                       COALESCE(NULLIF(w.current_mode,''), w.type),
                       wr.target_m3h, wr.effective_date
                FROM wells w
                JOIN well_regulation_history wr ON wr.well_id=w.id
                WHERE w.status='active'
                  AND COALESCE(NULLIF(w.current_mode,''), w.type) IN ('VR','PR')
                  AND wr.effective_date=(
                    SELECT MAX(wr2.effective_date)
                    FROM well_regulation_history wr2
                    WHERE wr2.well_id=w.id AND wr2.effective_date<=?
                  ) {block_clause}
                """,
                well_params,
            )
            con.execute(
                f"""
                INSERT OR IGNORE INTO daily_collector_regulations(
                    date, block_id, acid_pipeline_id, target_gpl,
                    source_effective_date
                )
                SELECT ?, ap.block_id, ap.id, cr.target_gpl, cr.effective_date
                FROM acid_pipelines ap
                JOIN collector_regulation_history cr
                  ON cr.acid_pipeline_id=ap.id
                WHERE ap.is_active=1
                  AND cr.effective_date=(
                    SELECT MAX(cr2.effective_date)
                    FROM collector_regulation_history cr2
                    WHERE cr2.acid_pipeline_id=ap.id AND cr2.effective_date<=?
                  ) {collector_clause}
                """,
                collector_params,
            )

    def values_for_block(self, block_id: int, day: str) -> dict[str, list[dict]]:
        self.ensure_day(day, block_id)
        with self.db.connect() as con:
            wells = list(con.execute(
                """
                SELECT w.id, w.well_no, dwr.well_type, dwr.target_m3h
                FROM daily_well_regulations dwr
                JOIN wells w ON w.id=dwr.well_id
                WHERE dwr.date=? AND dwr.block_id=?
                ORDER BY dwr.well_type, w.well_no
                """,
                (day, block_id),
            ))
            collectors = list(con.execute(
                """
                SELECT ap.id, ap.name, vp.name AS vr_collector,
                       dcr.target_gpl
                FROM daily_collector_regulations dcr
                JOIN acid_pipelines ap ON ap.id=dcr.acid_pipeline_id
                LEFT JOIN vr_pipelines vp ON vp.id=ap.vr_pipeline_id
                WHERE dcr.date=? AND dcr.block_id=?
                ORDER BY ap.pipeline_no, ap.name
                """,
                (day, block_id),
            ))
        return {
            "vr": self.well_order.sort_rows(
                [row for row in wells if row["well_type"] == "VR"],
                "regulations_vr", block_id,
            ),
            "pr": self.well_order.sort_rows(
                [row for row in wells if row["well_type"] == "PR"],
                "regulations_pr", block_id,
            ),
            "collectors": collectors,
        }

    def save_for_day(
        self,
        block_id: int,
        day: str,
        vr_values: list[tuple[int, float]],
        pr_values: list[tuple[int, float]],
        collector_values: list[tuple[int, float]],
    ) -> None:
        if self.is_approved(day):
            raise ValidationError("Закрытые сутки изменять нельзя")
        values = [*vr_values, *pr_values]
        if any(value < 0 for _item_id, value in [*values, *collector_values]):
            raise ValidationError("Регламент не может быть отрицательным")
        with self.db.connect() as con:
            for well_type, rows in (("VR", vr_values), ("PR", pr_values)):
                for well_id, target in rows:
                    target = round(float(target), 1)
                    con.execute(
                        """
                        INSERT INTO well_regulation_history(
                            effective_date, well_id, target_m3h
                        ) VALUES (?, ?, ?)
                        ON CONFLICT(effective_date, well_id) DO UPDATE SET
                            target_m3h=excluded.target_m3h,
                            created_at=datetime('now')
                        """,
                        (day, well_id, target),
                    )
                    con.execute(
                        """
                        INSERT INTO daily_well_regulations(
                            date, block_id, well_id, well_type, target_m3h,
                            source_effective_date
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(date, well_id) DO UPDATE SET
                            target_m3h=excluded.target_m3h,
                            source_effective_date=excluded.source_effective_date
                        """,
                        (day, block_id, well_id, well_type, target, day),
                    )
            for pipeline_id, target in collector_values:
                target = round(float(target), 1)
                con.execute(
                    """
                    INSERT INTO collector_regulation_history(
                        effective_date, acid_pipeline_id, target_gpl
                    ) VALUES (?, ?, ?)
                    ON CONFLICT(effective_date, acid_pipeline_id) DO UPDATE SET
                        target_gpl=excluded.target_gpl,
                        created_at=datetime('now')
                    """,
                    (day, pipeline_id, target),
                )
                con.execute(
                    """
                    INSERT INTO daily_collector_regulations(
                        date, block_id, acid_pipeline_id, target_gpl,
                        source_effective_date
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(date, acid_pipeline_id) DO UPDATE SET
                        target_gpl=excluded.target_gpl,
                        source_effective_date=excluded.source_effective_date
                    """,
                    (day, block_id, pipeline_id, target, day),
                )
                con.execute(
                    "UPDATE acid_pipelines SET regulation_acidity_gpl=? WHERE id=?",
                    (target, pipeline_id),
                )
