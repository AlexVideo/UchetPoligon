from __future__ import annotations

import json
from typing import Any, Dict, Optional

from core.db.dao import Database
from core.models.readings import DailySummary


class DailyWorkflowService:
    """Сквозной процесс: ввод → проверка → сверка кислоты → закрытие."""

    def __init__(self, db: Database):
        self.db = db

    def _audit(self, con, action: str, entity: str, payload: dict) -> None:
        con.execute(
            "INSERT INTO audit_log(action, entity, payload) VALUES (?, ?, ?)",
            (action, entity, json.dumps(payload, ensure_ascii=False)),
        )

    def create_daily_summary(self, date: str, created_by: str = "dispatcher") -> int:
        with self.db.connect() as con:
            con.execute(
                """
                INSERT OR IGNORE INTO daily_summaries(date, created_by, status)
                VALUES (?, ?, 'draft')
                """,
                (date, created_by),
            )
            row = con.execute(
                "SELECT id FROM daily_summaries WHERE date = ?", (date,)
            ).fetchone()
            return int(row["id"])

    def get_daily_summary(self, date: str) -> Optional[DailySummary]:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM daily_summaries WHERE date = ?", (date,)
            ).fetchone()
        return DailySummary(**row) if row else None

    def update_daily_summary_calculations(self, date: str) -> bool:
        self.create_daily_summary(date)
        with self.db.connect() as con:
            totals = con.execute(
                """
                SELECT
                    COALESCE(SUM(vr_volume_m3), 0) AS total_vr,
                    COALESCE(SUM(MAX(pr_counter_curr - pr_counter_prev_eff, 0)), 0)
                        AS total_pr
                FROM daily_readings
                WHERE date = ?
                """,
                (date,),
            ).fetchone()
            acid = con.execute(
                """
                SELECT COALESCE(SUM(acid_tons), 0) AS total_acid
                FROM acid_distribution WHERE date = ?
                """,
                (date,),
            ).fetchone()
            con.execute(
                """
                UPDATE daily_summaries
                SET total_vr_volume_m3 = ?, total_pr_volume_m3 = ?,
                    total_acid_consumption_tons = ?
                WHERE date = ?
                """,
                (totals["total_vr"], totals["total_pr"], acid["total_acid"], date),
            )
        return True

    def get_block_day_rows(self, date: str) -> list[dict]:
        """Текущие итоги каждого блока для дашборда и печати."""
        with self.db.connect() as con:
            return list(
                con.execute(
                    """
                    SELECT b.id AS block_id, b.block_no,
                           COALESCE(SUM(dr.vr_volume_m3), 0) AS vr_volume_m3,
                           COALESCE(SUM(MAX(dr.pr_counter_curr
                                            - dr.pr_counter_prev_eff, 0)), 0)
                               AS pr_volume_m3,
                           COALESCE(ad.acid_tons, 0) AS acid_tons,
                           COUNT(dr.id) AS readings_count,
                           SUM(CASE WHEN dr.status IN ('validated','reconciled','approved')
                                    THEN 1 ELSE 0 END) AS checked_count
                    FROM blocks b
                    LEFT JOIN daily_readings dr
                      ON dr.block_id = b.id AND dr.date = ?
                    LEFT JOIN acid_distribution ad
                      ON ad.block_id = b.id AND ad.date = ?
                    GROUP BY b.id, b.block_no, ad.acid_tons
                    ORDER BY b.block_no
                    """,
                    (date, date),
                )
            )

    def validate_block_readings(
        self, date: str, block_id: int, validated_by: str = "dispatcher"
    ) -> Dict[str, Any]:
        errors: list[str] = []
        with self.db.connect() as con:
            wells = list(
                con.execute(
                    """
                    SELECT id, well_no, COALESCE(NULLIF(current_mode, ''), type) AS mode
                    FROM wells WHERE block_id = ? AND status = 'active'
                    ORDER BY well_no
                    """,
                    (block_id,),
                )
            )
            readings = {
                row["well_id"]: row
                for row in con.execute(
                    "SELECT * FROM daily_readings WHERE date = ? AND block_id = ?",
                    (date, block_id),
                )
            }
            for well in wells:
                reading = readings.get(well["id"])
                if not reading:
                    errors.append(f"Скважина {well['well_no']}: нет показаний")
                    continue
                mode = well["mode"]
                if mode == "PR":
                    if reading["pr_counter_curr"] is None:
                        errors.append(f"Скважина {well['well_no']}: нет текущего счётчика ПР")
                    elif reading["pr_counter_curr"] < reading["pr_counter_prev_eff"]:
                        errors.append(f"Скважина {well['well_no']}: счётчик ПР уменьшился")
                elif mode == "VR" and reading["vr_volume_m3"] is None:
                    errors.append(f"Скважина {well['well_no']}: нет объёма ВР")
                hours = (reading["pr_hours"] or 0) if mode == "PR" else (reading["vr_hours"] or 0)
                downtime = (
                    (reading["pr_downtime_h"] or 0)
                    if mode == "PR"
                    else (reading["vr_downtime_h"] or 0)
                )
                if hours < 0 or hours > 24 or downtime < 0 or downtime > 24:
                    errors.append(f"Скважина {well['well_no']}: часы вне диапазона 0–24")

            if not errors and readings:
                con.execute(
                    """
                    UPDATE daily_readings
                    SET status='validated', validated_by=?, validated_at=CURRENT_TIMESTAMP
                    WHERE date=? AND block_id=?
                    """,
                    (validated_by, date, block_id),
                )
                self._audit(
                    con,
                    "validate",
                    "block_day",
                    {"date": date, "block_id": block_id, "by": validated_by},
                )
        return {"is_valid": not errors and bool(wells), "errors": errors}

    def validate_daily_readings(
        self, date: str, block_id: int, validated_by: str
    ) -> bool:
        return self.validate_block_readings(date, block_id, validated_by)["is_valid"]

    def finalize_missing_well_readings(self, date: str) -> None:
        """На закрытии: пустой ПР сохраняет счётчик, пустой ВР равен нулю."""
        self.create_daily_summary(date)
        with self.db.connect() as con:
            wells = list(con.execute(
                """
                SELECT id, block_id, COALESCE(NULLIF(current_mode,''), type) AS mode
                FROM wells WHERE status='active' ORDER BY id
                """
            ))
            for well in wells:
                current = con.execute(
                    "SELECT * FROM daily_readings WHERE date=? AND well_id=?",
                    (date, well["id"]),
                ).fetchone()
                previous = con.execute(
                    """
                    SELECT pr_counter_curr, reading_time FROM daily_readings
                    WHERE well_id=? AND date<? ORDER BY date DESC, id DESC LIMIT 1
                    """,
                    (well["id"], date),
                ).fetchone()
                previous_value = (
                    current["pr_counter_prev_eff"]
                    if current and current["pr_counter_prev_eff"] is not None
                    else (
                        previous["pr_counter_curr"]
                        if previous and previous["pr_counter_curr"] is not None
                        else 0.0
                    )
                )
                previous_counter = float(previous_value)
                if current:
                    if well["mode"] == "PR" and current["pr_counter_curr"] is None:
                        con.execute(
                            """
                            UPDATE daily_readings SET pr_counter_prev_eff=?,
                                pr_counter_curr=?, daily_pr_debit_m3h=0,
                                pr_hours=24, pr_downtime_h=0,
                                comment=COALESCE(comment,'Автоматически: ПР=0')
                            WHERE id=?
                            """,
                            (previous_counter, previous_counter, current["id"]),
                        )
                    elif well["mode"] == "VR" and current["daily_vr_injectivity_m3h"] is None:
                        con.execute(
                            """
                            UPDATE daily_readings SET daily_vr_injectivity_m3h=0,
                                vr_volume_m3=0, vr_hours=24, vr_downtime_h=0,
                                comment=COALESCE(comment,'Автоматически: ВР=0')
                            WHERE id=?
                            """,
                            (current["id"],),
                        )
                    continue
                is_pr = well["mode"] == "PR"
                con.execute(
                    """
                    INSERT INTO daily_readings(
                        date, block_id, well_id, reading_time, reading_time_prev,
                        pr_counter_prev_eff, pr_counter_curr, pr_hours,
                        pr_downtime_h, vr_volume_m3, vr_hours, vr_downtime_h,
                        daily_pr_debit_m3h, daily_vr_injectivity_m3h,
                        comment, status, created_by
                    ) VALUES (?, ?, ?, '21:00', ?, ?, ?, ?, 0, 0, ?, 0, ?, ?, ?,
                              'draft', 'system')
                    """,
                    (
                        date, well["block_id"], well["id"],
                        previous["reading_time"] if previous else None,
                        previous_counter if is_pr else 0.0,
                        previous_counter if is_pr else 0.0,
                        24.0 if is_pr else 0.0,
                        24.0 if not is_pr else 0.0,
                        0.0 if is_pr else None,
                        0.0 if not is_pr else None,
                        "Автоматически: ПР=0" if is_pr else "Автоматически: ВР=0",
                    ),
                )

    def approve_daily_summary(
        self, date: str, approved_by: str, comment: str | None = None
    ) -> bool:
        self.finalize_missing_well_readings(date)
        from core.services.acid import AcidService
        acid_service = AcidService(self.db)
        acid_service.finalize_missing_meter_readings(date)
        acid_service.recalculate_and_store(date)
        self.update_daily_summary_calculations(date)
        with self.db.connect() as con:
            tank_count = con.execute(
                "SELECT COUNT(*) AS n FROM acid_tanks WHERE is_active = 1"
            ).fetchone()["n"]
            acid = con.execute(
                "SELECT status FROM acid_day_status WHERE date = ?", (date,)
            ).fetchone()
            acid_ok = not tank_count or (
                acid and acid["status"] in ("reconciled", "approved")
            )
            if not acid_ok:
                return False

            con.execute(
                """
                UPDATE daily_summaries
                SET status='approved', approved_by=?, approved_at=CURRENT_TIMESTAMP,
                    technologist_comment=?
                WHERE date=?
                """,
                (approved_by, comment, date),
            )
            con.execute(
                "UPDATE daily_readings SET status='approved', approved_by=?, "
                "approved_at=CURRENT_TIMESTAMP WHERE date=?",
                (approved_by, date),
            )
            if acid:
                con.execute(
                    "UPDATE acid_day_status SET status='approved', "
                    "approved_at=CURRENT_TIMESTAMP WHERE date=?",
                    (date,),
                )
            self._audit(
                con,
                "approve",
                "daily_summary",
                {"date": date, "by": approved_by, "comment": comment},
            )
        return True

    def get_workflow_status(self, date: str) -> Dict[str, Any]:
        with self.db.connect() as con:
            summary = con.execute(
                "SELECT * FROM daily_summaries WHERE date = ?", (date,)
            ).fetchone()
            acid = con.execute(
                "SELECT * FROM acid_day_status WHERE date = ?", (date,)
            ).fetchone()
        blocks = self.get_block_day_rows(date)
        total = sum(row["readings_count"] for row in blocks)
        checked = sum(row["checked_count"] or 0 for row in blocks)
        return {
            "date": date,
            "summary": summary,
            "acid": acid,
            "blocks": blocks,
            "progress": {
                "readings_percent": round(checked / total * 100, 1) if total else 0.0,
                "acid_reconciled": bool(
                    acid and acid["status"] in ("reconciled", "approved")
                ),
                "approved": bool(summary and summary["status"] == "approved"),
            },
        }

    def get_daily_report_data(self, date: str) -> Dict[str, Any]:
        self.update_daily_summary_calculations(date)
        status = self.get_workflow_status(date)
        with self.db.connect() as con:
            status["readings"] = list(
                con.execute(
                    """
                    SELECT dr.*, b.block_no, w.well_no,
                           COALESCE(NULLIF(w.current_mode, ''), w.type) AS well_mode
                    FROM daily_readings dr
                    JOIN blocks b ON b.id=dr.block_id
                    JOIN wells w ON w.id=dr.well_id
                    WHERE dr.date=? ORDER BY b.block_no, w.well_no
                    """,
                    (date,),
                )
            )
            status["acid_distribution"] = list(
                con.execute(
                    """
                    SELECT ad.*, b.block_no FROM acid_distribution ad
                    JOIN blocks b ON b.id=ad.block_id
                    WHERE ad.date=? ORDER BY b.block_no
                    """,
                    (date,),
                )
            )
        return status
