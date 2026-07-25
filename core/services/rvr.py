from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any

from core.db.dao import Database
from core.services.well_order import WellOrderService


_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class RvrService:
    """Справочник и журнал ремонтно-восстановительных работ."""

    def __init__(self, db: Database):
        self.db = db
        self.order = WellOrderService(db)

    def list_types(self, active_only: bool = False) -> list[dict]:
        where = "WHERE is_active=1" if active_only else ""
        with self.db.connect() as con:
            return list(con.execute(
                f"""
                SELECT rt.*
                FROM rvr_types rt
                {where}
                ORDER BY is_active DESC, short_code COLLATE NOCASE, name
                """
            ))

    def save_type(
        self,
        name: str,
        short_code: str,
        color: str,
        type_id: int | None = None,
    ) -> int:
        name = (name or "").strip()
        short_code = (short_code or "").strip().upper()
        color = (color or "").strip().upper()
        if not name:
            raise ValueError("Введите наименование вида РВР")
        if not short_code:
            raise ValueError("Введите краткое обозначение")
        if len(short_code) > 12:
            raise ValueError("Краткое обозначение должно быть не длиннее 12 знаков")
        if not _COLOR_RE.fullmatch(color):
            raise ValueError("Цвет должен быть указан в формате #RRGGBB")
        with self.db.connect() as con:
            duplicate = con.execute(
                """
                SELECT id FROM rvr_types
                WHERE (name=? COLLATE NOCASE OR short_code=? COLLATE NOCASE)
                  AND (? IS NULL OR id<>?)
                """,
                (name, short_code, type_id, type_id),
            ).fetchone()
            if duplicate:
                raise ValueError("Такое наименование или обозначение уже используется")
            if type_id is None:
                cursor = con.execute(
                    """
                    INSERT INTO rvr_types(
                        name, short_code, default_color, default_cost, is_active,
                        created_at
                    ) VALUES (?, ?, ?, 0, 1, CURRENT_TIMESTAMP)
                    """,
                    (name, short_code, color),
                )
                return int(cursor.lastrowid)
            updated = con.execute(
                """
                UPDATE rvr_types
                SET name=?, short_code=?, default_color=?, is_active=1,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
                """,
                (name, short_code, color, type_id),
            )
            if updated.rowcount != 1:
                raise ValueError("Вид РВР не найден")
            return int(type_id)

    def archive_or_delete_type(self, type_id: int) -> str:
        with self.db.connect() as con:
            count = con.execute(
                "SELECT COUNT(*) AS n FROM rvr_events WHERE rvr_type_id=?",
                (type_id,),
            ).fetchone()["n"]
            if count:
                con.execute(
                    """
                    UPDATE rvr_types SET is_active=0, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                    """,
                    (type_id,),
                )
                return "archived"
            con.execute("DELETE FROM rvr_types WHERE id=?", (type_id,))
            return "deleted"

    def restore_type(self, type_id: int) -> None:
        with self.db.connect() as con:
            con.execute(
                """
                UPDATE rvr_types SET is_active=1, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
                """,
                (type_id,),
            )

    def list_blocks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT id, block_no FROM blocks
                WHERE COALESCE(status,'active')='active'
                ORDER BY dashboard_order, block_no
                """
            ))

    def structure_filters(self) -> dict[str, list[dict]]:
        with self.db.connect() as con:
            return {
                "flanks": list(con.execute(
                    "SELECT id,name FROM flanks ORDER BY name"
                )),
                "warehouses": list(con.execute(
                    """
                    SELECT id,name FROM acid_warehouses
                    WHERE status='active' ORDER BY name
                    """
                )),
                "cells": list(con.execute(
                    "SELECT id,name FROM vl_cells WHERE status='active' ORDER BY name"
                )),
                "sites": list(con.execute(
                    """
                    SELECT id,name FROM production_sites
                    WHERE status='active' ORDER BY name
                    """
                )),
            }

    def list_wells(self, block_id: int | None = None) -> list[dict]:
        params: tuple[Any, ...] = ()
        where = ""
        if block_id is not None:
            where = "AND w.block_id=?"
            params = (block_id,)
        with self.db.connect() as con:
            rows = list(con.execute(
                f"""
                SELECT w.id, w.well_no, w.block_id, b.block_no,
                       COALESCE(NULLIF(w.current_mode,''),w.type) AS well_type
                FROM wells w
                JOIN blocks b ON b.id=w.block_id
                WHERE w.status='active' {where}
                """,
                params,
            ))
        if block_id is not None:
            return self.order.sort_mixed_rows(rows, block_id)
        grouped: dict[int, list[dict]] = {}
        for row in rows:
            grouped.setdefault(int(row["block_id"]), []).append(row)
        result = []
        block_order = [int(row["id"]) for row in self.list_blocks()]
        for current_block_id in block_order:
            result.extend(
                self.order.sort_mixed_rows(
                    grouped.get(current_block_id, []), current_block_id
                )
            )
        return result

    def _assert_day_editable(self, con, day: str) -> None:
        status = con.execute(
            "SELECT status FROM daily_summaries WHERE date=?", (day,)
        ).fetchone()
        if status and status["status"] == "approved":
            raise ValueError("Сутки закрыты. РВР доступны только для просмотра")

    def day_is_approved(self, day: str) -> bool:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT status FROM daily_summaries WHERE date=?", (day,)
            ).fetchone()
        return bool(row and row["status"] == "approved")

    def add_event(
        self, day: str, well_id: int, rvr_type_id: int, note: str | None = None
    ) -> int:
        date.fromisoformat(day)
        with self.db.connect() as con:
            self._assert_day_editable(con, day)
            well = con.execute(
                "SELECT id FROM wells WHERE id=? AND status='active'", (well_id,)
            ).fetchone()
            rvr_type = con.execute(
                "SELECT id FROM rvr_types WHERE id=? AND is_active=1",
                (rvr_type_id,),
            ).fetchone()
            if not well or not rvr_type:
                raise ValueError("Скважина или вид РВР не найден")
            cursor = con.execute(
                """
                INSERT INTO rvr_events(
                    date, well_id, rvr_type_id, duration_h, cost, note, created_at
                ) VALUES (?, ?, ?, 0, 0, ?, CURRENT_TIMESTAMP)
                """,
                (day, well_id, rvr_type_id, (note or "").strip() or None),
            )
            return int(cursor.lastrowid)

    def update_event(
        self,
        event_id: int,
        day: str,
        well_id: int,
        rvr_type_id: int,
        note: str | None = None,
    ) -> None:
        date.fromisoformat(day)
        with self.db.connect() as con:
            old = con.execute(
                "SELECT date FROM rvr_events WHERE id=?", (event_id,)
            ).fetchone()
            if not old:
                raise ValueError("Запись РВР не найдена")
            self._assert_day_editable(con, old["date"])
            self._assert_day_editable(con, day)
            con.execute(
                """
                UPDATE rvr_events
                SET date=?, well_id=?, rvr_type_id=?, note=?,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
                """,
                (
                    day,
                    well_id,
                    rvr_type_id,
                    (note or "").strip() or None,
                    event_id,
                ),
            )

    def delete_event(self, event_id: int) -> None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT date FROM rvr_events WHERE id=?", (event_id,)
            ).fetchone()
            if not row:
                return
            self._assert_day_editable(con, row["date"])
            con.execute("DELETE FROM rvr_events WHERE id=?", (event_id,))

    def events(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        rvr_type_id: int | None = None,
        block_id: int | None = None,
        well_id: int | None = None,
        flank_id: int | None = None,
        warehouse_id: int | None = None,
        cell_id: int | None = None,
        site_id: int | None = None,
    ) -> list[dict]:
        clauses = ["1=1"]
        params: list[Any] = []
        for expression, value in (
            ("re.date>=?", date_from),
            ("re.date<=?", date_to),
            ("re.rvr_type_id=?", rvr_type_id),
            ("w.block_id=?", block_id),
            ("re.well_id=?", well_id),
            ("b.flank_id=?", flank_id),
            ("b.acid_warehouse_id=?", warehouse_id),
            ("b.vl_cell_id=?", cell_id),
            ("b.site_id=?", site_id),
        ):
            if value is not None:
                clauses.append(expression)
                params.append(value)
        with self.db.connect() as con:
            return list(con.execute(
                f"""
                SELECT re.id, re.date, re.well_id, re.rvr_type_id, re.note,
                       w.well_no, w.block_id, b.block_no,
                       COALESCE(
                           (SELECT h.mode FROM well_mode_history h
                            WHERE h.well_id=w.id AND h.date_from<=re.date
                              AND (h.date_to IS NULL OR h.date_to>=re.date)
                            ORDER BY h.date_from DESC, h.id DESC LIMIT 1),
                           NULLIF(w.current_mode,''), w.type
                       ) AS well_type,
                       rt.name AS type_name, rt.short_code,
                       rt.default_color AS color,
                       COALESCE(ds.status, 'draft') AS day_status
                FROM rvr_events re
                JOIN wells w ON w.id=re.well_id
                JOIN blocks b ON b.id=w.block_id
                JOIN rvr_types rt ON rt.id=re.rvr_type_id
                LEFT JOIN daily_summaries ds ON ds.date=re.date
                WHERE {' AND '.join(clauses)}
                ORDER BY re.date DESC, b.dashboard_order, b.block_no,
                         w.well_no, rt.short_code, re.id
                """,
                params,
            ))

    def daily_summary(self, day: str) -> list[dict]:
        rows = self.events(date_from=day, date_to=day)
        grouped: dict[int, dict] = {}
        for row in rows:
            item = grouped.setdefault(
                row["rvr_type_id"],
                {
                    "rvr_type_id": row["rvr_type_id"],
                    "short_code": row["short_code"],
                    "type_name": row["type_name"],
                    "color": row["color"],
                    "wells": [],
                    "count": 0,
                },
            )
            well_label = f"{row['block_no']} / {row['well_no']}"
            if well_label not in item["wells"]:
                item["wells"].append(well_label)
            item["count"] += 1
        return list(grouped.values())

    def cell_events(self, block_id: int) -> dict[tuple[str, int], list[dict]]:
        rows = self.events(block_id=block_id)
        result: dict[tuple[str, int], list[dict]] = {}
        for row in rows:
            result.setdefault((row["date"], row["well_id"]), []).append(row)
        return result

    def effectiveness(self, event_id: int) -> dict:
        with self.db.connect() as con:
            event = con.execute(
                """
                SELECT re.id,re.date,re.well_id,w.well_no,b.block_no,
                       COALESCE(
                           (SELECT h.mode FROM well_mode_history h
                            WHERE h.well_id=w.id AND h.date_from<=re.date
                              AND (h.date_to IS NULL OR h.date_to>=re.date)
                            ORDER BY h.date_from DESC,h.id DESC LIMIT 1),
                           NULLIF(w.current_mode,''),w.type
                       ) well_type,
                       rt.name type_name,rt.short_code,rt.default_color color
                FROM rvr_events re
                JOIN wells w ON w.id=re.well_id
                JOIN blocks b ON b.id=w.block_id
                JOIN rvr_types rt ON rt.id=re.rvr_type_id
                WHERE re.id=?
                """,
                (event_id,),
            ).fetchone()
            if not event:
                raise ValueError("Запись РВР не найдена")
            metric_column = (
                "daily_pr_debit_m3h"
                if event["well_type"] == "PR"
                else "daily_vr_injectivity_m3h"
            )
            rows = list(con.execute(
                f"""
                SELECT date,{metric_column} AS value
                FROM daily_readings
                WHERE well_id=? AND {metric_column} IS NOT NULL
                ORDER BY date
                """,
                (event["well_id"],),
            ))
            markers = list(con.execute(
                """
                SELECT re.date,rt.short_code,rt.default_color color
                FROM rvr_events re JOIN rvr_types rt ON rt.id=re.rvr_type_id
                WHERE re.well_id=?
                ORDER BY re.date,re.id
                """,
                (event["well_id"],),
            ))
        event_day = date.fromisoformat(event["date"])
        values = {
            date.fromisoformat(row["date"]): float(row["value"])
            for row in rows
            if row["value"] is not None
        }
        before = [
            value for day, value in sorted(values.items(), reverse=True)
            if day < event_day
        ][:3]
        baseline = sum(before) / len(before) if before else None

        def average_days(first: int, last: int) -> float | None:
            selected = [
                value
                for day, value in values.items()
                if event_day + timedelta(days=first)
                <= day
                <= event_day + timedelta(days=last)
            ]
            return sum(selected) / len(selected) if selected else None

        periods = [
            ("До РВР — среднее 3 замеров", baseline),
            ("День РВР", values.get(event_day)),
            ("Следующие сутки", values.get(event_day + timedelta(days=1))),
            ("Среднее за 3 суток после", average_days(1, 3)),
            ("Среднее за 7 суток после", average_days(1, 7)),
            ("Среднее за 14 суток после", average_days(1, 14)),
            ("Среднее за 30 суток после", average_days(1, 30)),
        ]
        comparison = [
            {
                "period": label,
                "value": value,
                "delta": value - baseline
                if value is not None and baseline is not None
                else None,
                "delta_pct": (
                    (value - baseline) / baseline * 100
                    if value is not None and baseline not in (None, 0)
                    else None
                ),
            }
            for label, value in periods
        ]
        chart_from = event_day - timedelta(days=14)
        chart_to = event_day + timedelta(days=30)
        return {
            "event": event,
            "metric_name": (
                "Дебит ПР" if event["well_type"] == "PR" else "Приёмистость ВР"
            ),
            "comparison": comparison,
            "points": [
                {"date": day.isoformat(), "value": value}
                for day, value in sorted(values.items())
                if chart_from <= day <= chart_to
            ],
            "markers": [
                row for row in markers
                if chart_from.isoformat() <= row["date"] <= chart_to.isoformat()
            ],
        }
