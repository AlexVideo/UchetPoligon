from __future__ import annotations

from typing import Any, Dict, List

from core.db.dao import Database


def _nz(value, default: float = 0.0) -> float:
    return float(value) if value is not None else float(default)


class AcidService:
    """Баланс ССК и корректировка расходов блоков по кислотным расходомерам."""

    def __init__(self, db: Database):
        self.db = db

    def list_tanks(self, warehouse_id: int | None = None) -> list[dict]:
        with self.db.connect() as con:
            where = "AND warehouse_id=?" if warehouse_id is not None else ""
            params = (warehouse_id,) if warehouse_id is not None else ()
            return list(
                con.execute(
                    f"SELECT * FROM acid_tanks WHERE is_active=1 {where} ORDER BY name",
                    params,
                )
            )

    def list_warehouses(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT id, name, supplies_cppr
                FROM acid_warehouses
                WHERE status='active'
                ORDER BY name
                """
            ))

    def set_cppr_supplier(self, warehouse_id: int | None) -> None:
        """Назначает единственный ССК, подающий кислоту в ЦППР."""
        with self.db.connect() as con:
            con.execute("UPDATE acid_warehouses SET supplies_cppr=0")
            if warehouse_id is not None:
                updated = con.execute(
                    """
                    UPDATE acid_warehouses SET supplies_cppr=1
                    WHERE id=? AND status='active'
                    """,
                    (warehouse_id,),
                )
                if updated.rowcount != 1:
                    raise ValueError("Выбранный ССК не найден или отключён")

    def upsert_warehouse_control(
        self,
        date: str,
        warehouse_id: int,
        q_total_counter_m3: float | None,
        cppr_consumption_t: float | None,
    ) -> None:
        """Сохраняет суточный Qобщ и независимый фиксированный расход ЦППР."""
        if q_total_counter_m3 is not None and q_total_counter_m3 < 0:
            raise ValueError("Показание Qобщ не может быть отрицательным")
        if cppr_consumption_t is not None and cppr_consumption_t < 0:
            raise ValueError("Расход ЦППР не может быть отрицательным")
        with self.db.connect() as con:
            warehouse = con.execute(
                """
                SELECT supplies_cppr FROM acid_warehouses
                WHERE id=? AND status='active'
                """,
                (warehouse_id,),
            ).fetchone()
            if not warehouse:
                raise ValueError("ССК не найден или отключён")
            if not warehouse["supplies_cppr"]:
                cppr_consumption_t = None
            previous = con.execute(
                """
                SELECT q_total_counter_m3
                FROM acid_warehouse_daily_control
                WHERE warehouse_id=? AND date<?
                  AND q_total_counter_m3 IS NOT NULL
                ORDER BY date DESC LIMIT 1
                """,
                (warehouse_id, date),
            ).fetchone()
            if (
                q_total_counter_m3 is not None
                and previous
                and q_total_counter_m3 < float(previous["q_total_counter_m3"])
            ):
                raise ValueError("Текущий Qобщ меньше предыдущего показания")
            con.execute(
                """
                INSERT INTO acid_warehouse_daily_control(
                    date, warehouse_id, q_total_counter_m3, cppr_consumption_t,
                    updated_at
                ) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(date, warehouse_id) DO UPDATE SET
                    q_total_counter_m3=excluded.q_total_counter_m3,
                    cppr_consumption_t=excluded.cppr_consumption_t,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    date,
                    warehouse_id,
                    q_total_counter_m3,
                    cppr_consumption_t,
                ),
            )
            self._invalidate_day(con, date)

    def warehouse_control_sheet(self, date: str) -> list[dict]:
        """Данные контроля Qобщ и фиксированного расхода ЦППР по всем ССК."""
        densities = self.warehouse_effective_densities(date)
        balances = self.calculate_warehouse_consumptions(date)
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                SELECT aw.id AS warehouse_id, aw.name AS warehouse_name,
                       aw.supplies_cppr,
                       current.q_total_counter_m3,
                       current.cppr_consumption_t,
                       (
                           SELECT previous.q_total_counter_m3
                           FROM acid_warehouse_daily_control previous
                           WHERE previous.warehouse_id=aw.id
                             AND previous.date<?
                             AND previous.q_total_counter_m3 IS NOT NULL
                           ORDER BY previous.date DESC LIMIT 1
                       ) AS previous_q_total_counter_m3
                FROM acid_warehouses aw
                LEFT JOIN acid_warehouse_daily_control current
                  ON current.warehouse_id=aw.id AND current.date=?
                WHERE aw.status='active'
                ORDER BY aw.name
                """,
                (date, date),
            ))
        result = []
        for row in rows:
            warehouse_id = row["warehouse_id"]
            density = float(densities.get(warehouse_id, 1820.0))
            previous = row["previous_q_total_counter_m3"]
            current = row["q_total_counter_m3"]
            q_volume = (
                float(current) - float(previous)
                if current is not None and previous is not None
                else None
            )
            q_tons = q_volume * density / 1000.0 if q_volume is not None else None
            warehouse_total = balances.get(warehouse_id)
            cppr = (
                float(row["cppr_consumption_t"])
                if row["cppr_consumption_t"] is not None
                else (0.0 if not row["supplies_cppr"] else None)
            )
            polygon = (
                float(warehouse_total) - float(cppr)
                if warehouse_total is not None and cppr is not None
                else None
            )
            result.append(
                {
                    "warehouse_id": warehouse_id,
                    "warehouse_name": row["warehouse_name"],
                    "supplies_cppr": bool(row["supplies_cppr"]),
                    "previous_q_total_counter_m3": previous,
                    "q_total_counter_m3": current,
                    "q_total_volume_m3": q_volume,
                    "density_kg_m3": density,
                    "q_total_consumption_t": q_tons,
                    "cppr_consumption_t": cppr,
                    "warehouse_consumption_t": warehouse_total,
                    "polygon_consumption_t": polygon,
                    "q_total_delta_t": (
                        q_tons - polygon
                        if q_tons is not None and polygon is not None
                        else None
                    ),
                }
            )
        return result

    def cppr_consumptions(self, date: str) -> dict[int, float | None]:
        return {
            row["warehouse_id"]: row["cppr_consumption_t"]
            for row in self.warehouse_control_sheet(date)
        }

    def cppr_history(self, date_from: str, date_to: str) -> list[dict]:
        """История фактически введённого фиксированного расхода ЦППР."""
        if date_from > date_to:
            raise ValueError("Начальная дата не может быть позже конечной")
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT control.date,
                       control.warehouse_id,
                       warehouse.name AS warehouse_name,
                       control.cppr_consumption_t
                FROM acid_warehouse_daily_control control
                JOIN acid_warehouses warehouse
                  ON warehouse.id=control.warehouse_id
                WHERE control.date BETWEEN ? AND ?
                  AND control.cppr_consumption_t IS NOT NULL
                ORDER BY control.date DESC, warehouse.name
                """,
                (date_from, date_to),
            ))

    def cppr_history_bounds(self) -> tuple[str | None, str | None]:
        with self.db.connect() as con:
            row = con.execute(
                """
                SELECT MIN(date) AS date_from, MAX(date) AS date_to
                FROM acid_warehouse_daily_control
                WHERE cppr_consumption_t IS NOT NULL
                """
            ).fetchone()
        return row["date_from"], row["date_to"]

    def acid_history_bounds(self) -> tuple[str | None, str | None]:
        with self.db.connect() as con:
            row = con.execute(
                """
                SELECT MIN(date) AS date_from, MAX(date) AS date_to
                FROM acid_levels
                """
            ).fetchone()
        return row["date_from"], row["date_to"]

    def warehouse_stock_history(
        self, date_from: str, date_to: str
    ) -> list[dict]:
        """Суточные приход, расход и остатки отдельно по каждому ССК."""
        if date_from > date_to:
            raise ValueError("Начальная дата не может быть позже конечной")
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                WITH level_totals AS (
                    SELECT levels.date,
                           tanks.warehouse_id,
                           SUM(COALESCE(levels.level_begin_t, 0)) AS previous_balance_t,
                           SUM(COALESCE(levels.level_end_t, 0)) AS current_balance_t
                    FROM acid_levels levels
                    JOIN acid_tanks tanks ON tanks.id=levels.tank_id
                    WHERE levels.date BETWEEN ? AND ?
                    GROUP BY levels.date, tanks.warehouse_id
                ),
                receipts AS (
                    SELECT date, warehouse_id, SUM(mass_t) AS receipt_t
                    FROM acid_truck_deliveries
                    WHERE date BETWEEN ? AND ?
                    GROUP BY date, warehouse_id
                )
                SELECT totals.date,
                       totals.warehouse_id,
                       warehouses.name AS warehouse_name,
                       totals.previous_balance_t,
                       COALESCE(receipts.receipt_t, 0) AS receipt_t,
                       totals.previous_balance_t
                           + COALESCE(receipts.receipt_t, 0)
                           - totals.current_balance_t AS consumption_t,
                       totals.current_balance_t
                FROM level_totals totals
                JOIN acid_warehouses warehouses
                  ON warehouses.id=totals.warehouse_id
                LEFT JOIN receipts
                  ON receipts.date=totals.date
                 AND receipts.warehouse_id=totals.warehouse_id
                ORDER BY totals.date DESC, warehouses.name
                """,
                (date_from, date_to, date_from, date_to),
            ))
        return [
            {
                **row,
                "previous_balance_t": round(float(row["previous_balance_t"]), 3),
                "receipt_t": round(float(row["receipt_t"]), 3),
                "consumption_t": round(float(row["consumption_t"]), 3),
                "current_balance_t": round(float(row["current_balance_t"]), 3),
            }
            for row in rows
        ]

    def acid_consumers_history(
        self, date_from: str, date_to: str
    ) -> list[dict]:
        """Суточный расход кислоты по блокам и отдельно по ЦППР."""
        if date_from > date_to:
            raise ValueError("Начальная дата не может быть позже конечной")
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT distribution.date,
                       blocks.acid_warehouse_id AS warehouse_id,
                       warehouses.name AS warehouse_name,
                       blocks.id AS consumer_id,
                       blocks.block_no AS consumer_name,
                       'Блок' AS consumer_type,
                       distribution.acid_tons AS consumption_t
                FROM acid_distribution distribution
                JOIN blocks ON blocks.id=distribution.block_id
                LEFT JOIN acid_warehouses warehouses
                  ON warehouses.id=blocks.acid_warehouse_id
                WHERE distribution.date BETWEEN ? AND ?

                UNION ALL

                SELECT control.date,
                       control.warehouse_id,
                       warehouses.name AS warehouse_name,
                       NULL AS consumer_id,
                       'ЦППР' AS consumer_name,
                       'ЦППР' AS consumer_type,
                       control.cppr_consumption_t AS consumption_t
                FROM acid_warehouse_daily_control control
                JOIN acid_warehouses warehouses
                  ON warehouses.id=control.warehouse_id
                WHERE control.date BETWEEN ? AND ?
                  AND control.cppr_consumption_t IS NOT NULL

                ORDER BY date DESC, warehouse_name, consumer_type, consumer_name
                """,
                (date_from, date_to, date_from, date_to),
            ))

    def acid_report_blocks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT id, block_no, acid_warehouse_id
                FROM blocks
                WHERE COALESCE(status, 'active')='active'
                ORDER BY COALESCE(dashboard_order, 2147483647), block_no
                """
            ))

    def validate_cppr_consumption(self, date: str) -> list[dict]:
        errors = []
        for row in self.warehouse_control_sheet(date):
            if row["supplies_cppr"] and row["cppr_consumption_t"] is None:
                errors.append(
                    {
                        "warehouse_id": row["warehouse_id"],
                        "type": "missing_cppr_consumption",
                        "message": (
                            f"Не указан фиксированный расход в ЦППР: "
                            f"{row['warehouse_name']}"
                        ),
                    }
                )
        return errors

    def warehouse_density_sheet(
        self, date: str, warehouse_id: int | None = None
    ) -> list[dict]:
        where = "AND aw.id=?" if warehouse_id is not None else ""
        params = (date, date, warehouse_id) if warehouse_id is not None else (date, date)
        with self.db.connect() as con:
            return list(con.execute(
                f"""
                SELECT aw.id AS warehouse_id, aw.name AS warehouse_name,
                       COALESCE(awd.density_kg_m3, (
                           SELECT prev.density_kg_m3
                           FROM acid_warehouse_density prev
                           WHERE prev.warehouse_id=aw.id AND prev.date<?
                           ORDER BY prev.date DESC LIMIT 1
                       ), 1820.0) AS density_kg_m3,
                       awd.date IS NOT NULL AS is_saved
                FROM acid_warehouses aw
                LEFT JOIN acid_warehouse_density awd
                  ON awd.warehouse_id=aw.id AND awd.date=?
                WHERE aw.status='active' {where}
                ORDER BY aw.name
                """,
                params,
            ))

    def upsert_warehouse_density(
        self, date: str, warehouse_id: int, density_kg_m3: float
    ) -> None:
        if density_kg_m3 <= 0:
            raise ValueError("Плотность должна быть больше нуля")
        with self.db.connect() as con:
            con.execute(
                """
                INSERT INTO acid_warehouse_density(
                    date, warehouse_id, density_kg_m3, reading_time
                ) VALUES (?, ?, ?, '00:00')
                ON CONFLICT(date, warehouse_id) DO UPDATE SET
                    density_kg_m3=excluded.density_kg_m3,
                    reading_time='00:00'
                """,
                (date, warehouse_id, density_kg_m3),
            )
            self._invalidate_day(con, date)

    def tank_density_sheet(
        self, date: str, warehouse_id: int | None = None
    ) -> list[dict]:
        where = "AND at.warehouse_id=?" if warehouse_id is not None else ""
        params = (date, date, warehouse_id) if warehouse_id is not None else (date, date)
        with self.db.connect() as con:
            return list(con.execute(
                f"""
                SELECT at.id AS tank_id, at.name AS tank_name,
                       aw.id AS warehouse_id, aw.name AS warehouse_name,
                       COALESCE(atd.density_kg_m3, (
                           SELECT prev.density_kg_m3
                           FROM acid_tank_density prev
                           WHERE prev.tank_id=at.id AND prev.date<?
                           ORDER BY prev.date DESC LIMIT 1
                       ), 1820.0) AS density_kg_m3,
                       atd.date IS NOT NULL AS is_saved
                FROM acid_tanks at
                JOIN acid_warehouses aw ON aw.id=at.warehouse_id
                LEFT JOIN acid_tank_density atd
                  ON atd.tank_id=at.id AND atd.date=?
                WHERE at.is_active=1 AND aw.status='active' {where}
                ORDER BY aw.name, at.name
                """,
                params,
            ))

    def upsert_tank_density(
        self, date: str, tank_id: int, density_kg_m3: float
    ) -> None:
        if density_kg_m3 <= 0:
            raise ValueError("Плотность должна быть больше нуля")
        with self.db.connect() as con:
            con.execute(
                """
                INSERT INTO acid_tank_density(
                    date, tank_id, density_kg_m3, reading_time
                ) VALUES (?, ?, ?, '00:00')
                ON CONFLICT(date, tank_id) DO UPDATE SET
                    density_kg_m3=excluded.density_kg_m3,
                    reading_time='00:00'
                """,
                (date, tank_id, density_kg_m3),
            )
            self._invalidate_day(con, date)

    def warehouse_effective_densities(self, date: str) -> dict[int, float]:
        """Средневзвешенная плотность ССК по объёмам его ёмкостей."""
        levels = self.level_sheet(date)
        weighted: dict[int, float] = {}
        volumes: dict[int, float] = {}
        fallback: dict[int, list[float]] = {}
        for row in levels:
            warehouse_id = row["warehouse_id"]
            density = float(row["density_kg_m3"] or 1820.0)
            volume = float(
                row["level_end_m3"]
                if row["level_end_m3"] is not None
                else (row["level_begin_m3"] or 0.0)
            )
            fallback.setdefault(warehouse_id, []).append(density)
            weighted[warehouse_id] = weighted.get(warehouse_id, 0.0) + volume * density
            volumes[warehouse_id] = volumes.get(warehouse_id, 0.0) + volume
        return {
            warehouse_id: (
                weighted[warehouse_id] / volumes[warehouse_id]
                if volumes[warehouse_id] > 0
                else sum(values) / len(values)
            )
            for warehouse_id, values in fallback.items()
        }

    def level_sheet(self, date: str, warehouse_id: int | None = None) -> list[dict]:
        """Все активные ёмкости с началом из прошлого конечного замера."""
        where = "AND at.warehouse_id=?" if warehouse_id is not None else ""
        params = (
            (date, date, date, date, date, date, date, warehouse_id)
            if warehouse_id is not None
            else (date, date, date, date, date, date, date)
        )
        with self.db.connect() as con:
            return list(con.execute(
                f"""
                SELECT at.id AS tank_id, at.name AS tank_name, at.capacity_t,
                       aw.id AS warehouse_id, aw.name AS warehouse_name,
                       al.id AS level_id,
                       COALESCE(al.level_begin_cm, (
                           SELECT prev.level_end_cm FROM acid_levels prev
                           WHERE prev.tank_id=at.id AND prev.date<?
                           ORDER BY prev.date DESC, prev.id DESC LIMIT 1
                       ), 0) AS level_begin_cm,
                       COALESCE(al.level_begin_m3, (
                           SELECT prev.level_end_m3 FROM acid_levels prev
                           WHERE prev.tank_id=at.id AND prev.date<?
                           ORDER BY prev.date DESC, prev.id DESC LIMIT 1
                       ), 0) AS level_begin_m3,
                       COALESCE(al.level_begin_t, (
                           SELECT prev.level_end_t FROM acid_levels prev
                           WHERE prev.tank_id=at.id AND prev.date<?
                           ORDER BY prev.date DESC, prev.id DESC LIMIT 1
                       ), 0) AS level_begin_t,
                       al.level_end_cm, al.level_end_m3, al.level_end_t,
                       COALESCE(atd.density_kg_m3, (
                           SELECT prevd.density_kg_m3
                           FROM acid_tank_density prevd
                           WHERE prevd.tank_id=at.id AND prevd.date<?
                           ORDER BY prevd.date DESC LIMIT 1
                       ), 1820.0) AS density_kg_m3,
                       COALESCE(atd.density_kg_m3, (
                           SELECT prevd.density_kg_m3
                           FROM acid_tank_density prevd
                           WHERE prevd.tank_id=at.id AND prevd.date<?
                           ORDER BY prevd.date DESC LIMIT 1
                       ), 1820.0) / 1000.0 AS density_t_per_m3
                FROM acid_tanks at
                JOIN acid_warehouses aw ON aw.id=at.warehouse_id
                LEFT JOIN acid_levels al ON al.tank_id=at.id AND al.date=?
                LEFT JOIN acid_tank_density atd
                  ON atd.tank_id=at.id AND atd.date=?
                WHERE at.is_active=1 AND aw.status='active' {where}
                ORDER BY aw.name, at.name
                """,
                params,
            ))

    def list_levels(self, date: str, warehouse_id: int | None = None) -> list[dict]:
        with self.db.connect() as con:
            where = "AND at.warehouse_id=?" if warehouse_id is not None else ""
            params = (date, warehouse_id) if warehouse_id is not None else (date,)
            return list(
                con.execute(
                    f"""
                    SELECT al.*, at.name AS tank_name
                    FROM acid_levels al
                    JOIN acid_tanks at ON at.id=al.tank_id
                    WHERE al.date=? {where} ORDER BY at.name
                    """,
                    params,
                )
            )

    def list_calibration(self, tank_id: int) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT cm, volume_m3 FROM tank_calibration
                WHERE tank_id=? ORDER BY cm
                """,
                (tank_id,),
            ))

    def replace_calibration(
        self, tank_id: int, points: list[tuple[int, float]]
    ) -> None:
        if len(points) < 2:
            raise ValueError("В градуировочной таблице должно быть минимум две строки")
        normalized = sorted((int(cm), float(volume)) for cm, volume in points)
        if normalized[0][0] < 0 or normalized[0][1] < 0:
            raise ValueError("Уровень и объём не могут быть отрицательными")
        for previous, current in zip(normalized, normalized[1:]):
            if current[0] <= previous[0]:
                raise ValueError("Уровни в сантиметрах не должны повторяться")
            if current[1] < previous[1]:
                raise ValueError("Объём должен возрастать вместе с уровнем")
        with self.db.connect() as con:
            con.execute("DELETE FROM tank_calibration WHERE tank_id=?", (tank_id,))
            con.executemany(
                """
                INSERT INTO tank_calibration(tank_id, cm, tons, volume_m3)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (tank_id, cm, round(volume * 1.82, 6), round(volume, 6))
                    for cm, volume in normalized
                ],
            )

    def generate_cylindrical_calibration(
        self, tank_id: int, height_cm: int = 600, volume_m3: float = 300.0
    ) -> None:
        if height_cm <= 0 or volume_m3 <= 0:
            raise ValueError("Высота и объём должны быть больше нуля")
        self.replace_calibration(
            tank_id,
            [
                (cm, volume_m3 * cm / height_cm)
                for cm in range(height_cm + 1)
            ],
        )
        with self.db.connect() as con:
            con.execute(
                "UPDATE acid_tanks SET height_cm=?, capacity_t=? WHERE id=?",
                (height_cm, volume_m3 * 1.82, tank_id),
            )

    def calibrated_volume(self, tank_id: int, level_cm: int) -> float:
        if level_cm < 0:
            raise ValueError("Уровень не может быть отрицательным")
        with self.db.connect() as con:
            row = con.execute(
                """
                SELECT volume_m3 FROM tank_calibration
                WHERE tank_id=? AND cm=?
                """,
                (tank_id, level_cm),
            ).fetchone()
        if not row:
            raise ValueError(
                f"В градуировочной таблице нет точного значения для {level_cm} см"
            )
        return float(row["volume_m3"])

    def upsert_level_cm(
        self,
        date: str,
        tank_id: int,
        level_end_cm: int,
        density_kg_m3: float,
        recalculate: bool = True,
    ) -> None:
        if density_kg_m3 <= 0:
            raise ValueError("Плотность должна быть больше нуля")
        self.upsert_tank_density(date, tank_id, density_kg_m3)
        end_volume = self.calibrated_volume(tank_id, level_end_cm)
        density_t_per_m3 = density_kg_m3 / 1000.0
        end_tons = end_volume * density_t_per_m3
        with self.db.connect() as con:
            current = con.execute(
                "SELECT * FROM acid_levels WHERE date=? AND tank_id=?",
                (date, tank_id),
            ).fetchone()
            previous = con.execute(
                """
                SELECT level_end_cm, level_end_m3, level_end_t
                FROM acid_levels WHERE tank_id=? AND date<?
                ORDER BY date DESC, id DESC LIMIT 1
                """,
                (tank_id, date),
            ).fetchone()
            begin_cm = (
                current["level_begin_cm"] if current and current["level_begin_cm"] is not None
                else (previous["level_end_cm"] if previous else 0)
            )
            begin_m3 = (
                current["level_begin_m3"] if current and current["level_begin_m3"] is not None
                else (previous["level_end_m3"] if previous else 0.0)
            )
            begin_t = (
                current["level_begin_t"] if current
                else (previous["level_end_t"] if previous else 0.0)
            )
            con.execute(
                """
                INSERT INTO acid_levels(
                    date, tank_id, level_begin_t, level_end_t,
                    level_begin_cm, level_end_cm, level_begin_m3, level_end_m3,
                    density_t_per_m3, receipts_t, transfers_in_t,
                    transfers_out_t, adjustments_t
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0)
                ON CONFLICT(date, tank_id) DO UPDATE SET
                    level_end_t=excluded.level_end_t,
                    level_end_cm=excluded.level_end_cm,
                    level_end_m3=excluded.level_end_m3,
                    density_t_per_m3=excluded.density_t_per_m3
                """,
                (
                    date, tank_id, begin_t, end_tons, begin_cm, level_end_cm,
                    begin_m3, end_volume, density_t_per_m3,
                ),
            )
            self._invalidate_day(con, date)
        if recalculate:
            self.recalculate_and_store(date)

    def upsert_level(
        self,
        date: str,
        tank_id: int,
        level_begin_t: float,
        level_end_t: float,
        transfers_in_t: float = 0.0,
        transfers_out_t: float = 0.0,
        adjustments_t: float = 0.0,
        note: str | None = None,
        recalculate: bool = True,
    ) -> None:
        values = (level_begin_t, level_end_t, transfers_in_t, transfers_out_t)
        if any(value < 0 for value in values):
            raise ValueError("Уровни и перемещения не могут быть отрицательными")
        with self.db.connect() as con:
            con.execute(
                """
                INSERT INTO acid_levels(
                    date, tank_id, level_begin_t, level_end_t, receipts_t,
                    transfers_in_t, transfers_out_t, adjustments_t, note
                ) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)
                ON CONFLICT(date, tank_id) DO UPDATE SET
                    level_begin_t=excluded.level_begin_t,
                    level_end_t=excluded.level_end_t,
                    transfers_in_t=excluded.transfers_in_t,
                    transfers_out_t=excluded.transfers_out_t,
                    adjustments_t=excluded.adjustments_t,
                    note=excluded.note
                """,
                (
                    date,
                    tank_id,
                    level_begin_t,
                    level_end_t,
                    transfers_in_t,
                    transfers_out_t,
                    adjustments_t,
                    note,
                ),
            )
            self._invalidate_day(con, date)
        if recalculate:
            self.recalculate_and_store(date)

    def list_deliveries(self, date: str, warehouse_id: int | None = None) -> list[dict]:
        with self.db.connect() as con:
            where = "AND d.warehouse_id=?" if warehouse_id is not None else ""
            params = (date, warehouse_id) if warehouse_id is not None else (date,)
            return list(
                con.execute(
                    f"""
                    SELECT d.*, aw.name AS warehouse_name
                    FROM acid_truck_deliveries d
                    JOIN acid_warehouses aw ON aw.id=d.warehouse_id
                    WHERE d.date=? {where} ORDER BY d.id
                    """,
                    params,
                )
            )

    def add_delivery(
        self,
        date: str,
        vehicle_plate: str,
        ttn_number: str,
        mass_t: float,
        warehouse_id: int,
        note: str | None = None,
        created_by: str = "dispatcher",
    ) -> int:
        vehicle_plate = vehicle_plate.strip()
        ttn_number = ttn_number.strip()
        if not vehicle_plate or not ttn_number:
            raise ValueError("Госномер и номер ТТН обязательны")
        if mass_t <= 0:
            raise ValueError("Масса прихода должна быть больше нуля")
        with self.db.connect() as con:
            cursor = con.execute(
                """
                INSERT INTO acid_truck_deliveries(
                    date, vehicle_plate, ttn_number, mass_t, warehouse_id,
                    note, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    date,
                    vehicle_plate,
                    ttn_number,
                    mass_t,
                    warehouse_id,
                    note,
                    created_by,
                ),
            )
            delivery_id = int(cursor.lastrowid)
            self._invalidate_day(con, date)
        self.recalculate_and_store(date)
        return delivery_id

    def delete_delivery(self, delivery_id: int) -> bool:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT date FROM acid_truck_deliveries WHERE id=?", (delivery_id,)
            ).fetchone()
            if not row:
                return False
            con.execute("DELETE FROM acid_truck_deliveries WHERE id=?", (delivery_id,))
            self._invalidate_day(con, row["date"])
            date = row["date"]
        self.recalculate_and_store(date)
        return True

    def finalize_missing_meter_readings(self, date: str) -> None:
        """Пустой кислотный счётчик равен предыдущему: объём за сутки 0 м³."""
        densities = self.warehouse_effective_densities(date)
        with self.db.connect() as con:
            pipelines = list(con.execute(
                """
                SELECT ap.id, b.acid_warehouse_id AS warehouse_id
                FROM acid_pipelines ap
                JOIN blocks b ON b.id=ap.block_id
                WHERE ap.is_active=1 ORDER BY ap.id
                """
            ))
            for pipeline in pipelines:
                pipeline_id = pipeline["id"]
                density_t_per_m3 = (
                    densities.get(pipeline["warehouse_id"], 1820.0) / 1000.0
                )
                current = con.execute(
                    """
                    SELECT * FROM acid_pipeline_readings
                    WHERE date=? AND acid_pipeline_id=?
                    """,
                    (date, pipeline_id),
                ).fetchone()
                previous = con.execute(
                    """
                    SELECT counter_curr, reading_time FROM acid_pipeline_readings
                    WHERE acid_pipeline_id=? AND date<?
                    ORDER BY date DESC, id DESC LIMIT 1
                    """,
                    (pipeline_id, date),
                ).fetchone()
                previous_value = (
                    current["counter_prev_eff"]
                    if current and current["counter_prev_eff"] is not None
                    else (
                        previous["counter_curr"]
                        if previous and previous["counter_curr"] is not None
                        else 0.0
                    )
                )
                previous_counter = float(previous_value)
                if current:
                    if current["counter_curr"] is None:
                        con.execute(
                            """
                            UPDATE acid_pipeline_readings
                            SET counter_prev_eff=?, counter_curr=?, volume_m3=0,
                                hours=24, downtime_h=0,
                                density_t_per_m3=?,
                                note='Автоматически: расход 0 м³'
                            WHERE id=?
                            """,
                            (
                                previous_counter, previous_counter,
                                density_t_per_m3, current["id"],
                            ),
                        )
                else:
                    con.execute(
                        """
                        INSERT INTO acid_pipeline_readings(
                            date, acid_pipeline_id, counter_prev_eff, counter_curr,
                            volume_m3, hours, downtime_h, note, reading_time,
                            reading_time_prev, density_t_per_m3
                        ) VALUES (?, ?, ?, ?, 0, 24, 0,
                                  'Автоматически: расход 0 м³', '21:00', ?, ?)
                        """,
                        (
                            date, pipeline_id, previous_counter, previous_counter,
                            previous["reading_time"] if previous else None,
                            density_t_per_m3,
                        ),
                    )
            self._invalidate_day(con, date)

    def _invalidate_day(self, con, date: str) -> None:
        con.execute(
            """
            INSERT INTO acid_day_status(date, status, updated_at)
            VALUES (?, 'draft', CURRENT_TIMESTAMP)
            ON CONFLICT(date) DO UPDATE SET
                status='draft', updated_at=CURRENT_TIMESTAMP,
                approved_at=NULL, reconciled_at=NULL
            """,
            (date,),
        )
        con.execute(
            """
            UPDATE daily_summaries SET status='draft', approved_by=NULL,
                approved_at=NULL WHERE date=? AND status='approved'
            """,
            (date,),
        )

    def calculate_warehouse_consumption(self, date: str) -> float:
        """Факт склада: начало + приход + вход − выход − конец."""
        return sum(self.calculate_warehouse_consumptions(date).values())

    def calculate_warehouse_consumptions(self, date: str) -> dict[int | None, float]:
        """Фактический расход отдельно по каждому складу."""
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                WITH deliveries AS (
                    SELECT warehouse_id, SUM(mass_t) AS receipts_t
                    FROM acid_truck_deliveries WHERE date=? GROUP BY warehouse_id
                ), levels AS (
                    SELECT at.warehouse_id,
                           SUM(al.level_begin_t) AS level_begin_t,
                           SUM(al.level_end_t) AS level_end_t,
                           SUM(COALESCE(al.transfers_in_t, 0)) AS transfers_in_t,
                           SUM(COALESCE(al.transfers_out_t, 0)) AS transfers_out_t,
                           SUM(COALESCE(al.adjustments_t, 0)) AS adjustments_t
                    FROM acid_levels al
                    JOIN acid_tanks at ON at.id=al.tank_id
                    WHERE al.date=? AND at.is_active=1
                    GROUP BY at.warehouse_id
                )
                SELECT l.warehouse_id,
                       l.level_begin_t + COALESCE(d.receipts_t, 0)
                       + l.transfers_in_t - l.transfers_out_t
                       + l.adjustments_t - l.level_end_t AS consumption_t
                FROM levels l
                LEFT JOIN deliveries d ON d.warehouse_id=l.warehouse_id
                """,
                (date, date),
            ))
        return {
            row["warehouse_id"]: float(row["consumption_t"] or 0.0)
            for row in rows
        }

    def get_vr_volumes_by_block(self, date: str) -> List[Dict[str, Any]]:
        with self.db.connect() as con:
            rows = list(
                con.execute(
                    """
                    SELECT dr.block_id, b.acid_warehouse_id AS warehouse_id,
                           SUM(dr.vr_volume_m3) AS vr_m3
                    FROM daily_readings dr
                    JOIN blocks b ON b.id=dr.block_id
                    WHERE dr.date=?
                    GROUP BY dr.block_id, b.acid_warehouse_id
                    HAVING SUM(dr.vr_volume_m3) > 0
                    """,
                    (date,),
                )
            )
        return [
            {
                "block_id": row["block_id"],
                "warehouse_id": row["warehouse_id"],
                "vr_m3": float(row["vr_m3"]),
            }
            for row in rows
        ]

    def get_preliminary_acid_by_block(self, date: str) -> List[Dict[str, Any]]:
        """Предварительная масса: разность счётчиков, м³ × плотность ССК, т/м³."""
        densities = self.warehouse_effective_densities(date)
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                SELECT b.id AS block_id, b.acid_warehouse_id AS warehouse_id,
                       COUNT(apr.id) AS readings_count,
                       COALESCE(SUM(
                           MAX(COALESCE(apr.volume_m3,
                               apr.counter_curr-apr.counter_prev_eff, 0), 0)
                       ), 0) AS preliminary_m3
                FROM blocks b
                LEFT JOIN acid_pipelines ap
                  ON ap.block_id=b.id AND ap.is_active=1
                LEFT JOIN acid_pipeline_readings apr
                  ON apr.acid_pipeline_id=ap.id AND apr.date=?
                WHERE COALESCE(b.status,'active')='active'
                  AND b.acid_warehouse_id IS NOT NULL
                GROUP BY b.id, b.acid_warehouse_id
                ORDER BY b.dashboard_order, b.block_no
                """,
                (date,),
            ))
        return [
            {
                "block_id": row["block_id"],
                "warehouse_id": row["warehouse_id"],
                "readings_count": int(row["readings_count"] or 0),
                "preliminary_m3": float(row["preliminary_m3"] or 0.0),
                "preliminary_t": (
                    float(row["preliminary_m3"] or 0.0)
                    * densities.get(row["warehouse_id"], 1820.0) / 1000.0
                ),
            }
            for row in rows
        ]

    def calculate_vr_share_allocation(self, date: str) -> Dict[str, Any]:
        warehouse_totals = {
            key: round(value, 3)
            for key, value in self.calculate_warehouse_consumptions(date).items()
        }
        warehouse = round(sum(warehouse_totals.values()), 3)
        cppr_by_warehouse = self.cppr_consumptions(date)
        cppr_total = round(
            sum(float(value or 0.0) for value in cppr_by_warehouse.values()), 3
        )
        polygon_totals = {
            warehouse_id: round(
                warehouse_consumption
                - float(cppr_by_warehouse.get(warehouse_id) or 0.0),
                3,
            )
            for warehouse_id, warehouse_consumption in warehouse_totals.items()
        }
        polygon_total = round(sum(polygon_totals.values()), 3)
        preliminary_rows = self.get_preliminary_acid_by_block(date)
        total_preliminary = sum(row["preliminary_t"] for row in preliminary_rows)
        if any(value < 0 for value in warehouse_totals.values()):
            return {
                "date": date,
                "warehouse_consumption_t": round(warehouse, 3),
                "cppr_consumption_t": cppr_total,
                "polygon_consumption_t": polygon_total,
                "total_preliminary_t": round(total_preliminary, 3),
                "allocation_method": "acid-meter-correction",
                "blocks": [],
                "status": "invalid_warehouse_balance",
            }
        if any(value < 0 for value in polygon_totals.values()):
            return {
                "date": date,
                "warehouse_consumption_t": round(warehouse, 3),
                "cppr_consumption_t": cppr_total,
                "polygon_consumption_t": polygon_total,
                "total_preliminary_t": round(total_preliminary, 3),
                "allocation_method": "acid-meter-correction",
                "blocks": [],
                "status": "invalid_cppr_consumption",
            }
        if not preliminary_rows:
            return {
                "date": date,
                "warehouse_consumption_t": round(warehouse, 3),
                "cppr_consumption_t": cppr_total,
                "polygon_consumption_t": polygon_total,
                "total_preliminary_t": round(total_preliminary, 3),
                "allocation_method": "acid-meter-correction",
                "blocks": [],
                "status": "no_data",
            }
        grouped: dict[int | None, list[dict]] = {}
        for row in preliminary_rows:
            grouped.setdefault(row["warehouse_id"], []).append(row)

        blocks = []
        used_fallback = False
        for warehouse_id, warehouse_consumption in polygon_totals.items():
            group = grouped.get(warehouse_id, [])
            preliminary_total = sum(row["preliminary_t"] for row in group)
            fallback_weights: dict[int, float] = {}
            allocation_basis = "current-meters"
            if abs(warehouse_consumption) >= 0.0005 and preliminary_total <= 0 and group:
                with self.db.connect() as con:
                    previous_rows = list(con.execute(
                        """
                        SELECT ad.block_id, ad.acid_tons
                        FROM acid_distribution ad
                        JOIN blocks b ON b.id=ad.block_id
                        WHERE b.acid_warehouse_id=? AND ad.date=(
                            SELECT MAX(ad2.date)
                            FROM acid_distribution ad2
                            JOIN blocks b2 ON b2.id=ad2.block_id
                            WHERE b2.acid_warehouse_id=? AND ad2.date<?
                        )
                        """,
                        (warehouse_id, warehouse_id, date),
                    ))
                active_block_ids = {row["block_id"] for row in group}
                previous_rows = [
                    row for row in previous_rows if row["block_id"] in active_block_ids
                ]
                previous_total = sum(max(0.0, _nz(row["acid_tons"])) for row in previous_rows)
                if previous_total > 0:
                    fallback_weights = {
                        row["block_id"]: max(0.0, _nz(row["acid_tons"])) / previous_total
                        for row in previous_rows
                    }
                    allocation_basis = "previous-day-shares"
                else:
                    fallback_weights = {
                        row["block_id"]: 1.0 / len(group) for row in group
                    }
                    allocation_basis = "equal-shares-no-history"
                used_fallback = True
            coefficient = warehouse_consumption / preliminary_total if preliminary_total > 0 else 0.0
            allocated_group = 0.0
            for index, row in enumerate(group):
                share = (
                    row["preliminary_t"] / preliminary_total
                    if preliminary_total
                    else fallback_weights.get(row["block_id"], 0.0)
                )
                acid_tons = round(
                    row["preliminary_t"] * coefficient
                    if preliminary_total else warehouse_consumption * share,
                    3,
                )
                if index == len(group) - 1:
                    acid_tons = round(warehouse_consumption - allocated_group, 3)
                allocated_group += acid_tons
                blocks.append(
                    {
                        "block_id": row["block_id"],
                        "warehouse_id": warehouse_id,
                        "preliminary_t": round(row["preliminary_t"], 3),
                        "coefficient": round(coefficient, 9),
                        "share": round(share, 6),
                        "acid_tons": acid_tons,
                        "allocation_basis": allocation_basis,
                    }
                )
        return {
            "date": date,
            "warehouse_consumption_t": round(warehouse, 3),
            "cppr_consumption_t": cppr_total,
            "polygon_consumption_t": polygon_total,
            "total_preliminary_t": round(total_preliminary, 3),
            "allocation_method": "acid-meter-correction",
            "blocks": blocks,
            "used_previous_shares_fallback": used_fallback,
            "status": "allocated",
        }

    def store_acid_allocation(self, date: str, allocation: Dict[str, Any]) -> bool:
        if allocation.get("status") != "allocated":
            with self.db.connect() as con:
                self._invalidate_day(con, date)
            return False
        with self.db.connect() as con:
            con.execute("DELETE FROM acid_distribution WHERE date=?", (date,))
            for block in allocation["blocks"]:
                con.execute(
                    """
                    INSERT INTO acid_distribution(
                        date, block_id, acid_tons, method, note
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        date,
                        block["block_id"],
                        block["acid_tons"],
                        allocation["allocation_method"],
                        f"Предв.: {block['preliminary_t']:.3f} т; "
                        f"K={block['coefficient']:.9f}; доля: {block['share']:.2%}; "
                        f"основание: {block.get('allocation_basis', 'current-meters')}",
                    ),
                )
            allocated = round(sum(block["acid_tons"] for block in allocation["blocks"]), 3)
            warehouse = allocation["warehouse_consumption_t"]
            cppr = allocation.get("cppr_consumption_t", 0.0)
            polygon = allocation.get("polygon_consumption_t", warehouse - cppr)
            delta = round(warehouse - cppr - allocated, 3)
            con.execute(
                """
                INSERT INTO acid_day_status(
                    date, warehouse_consumption_t, cppr_consumption_t,
                    polygon_consumption_t, allocated_t, delta_t,
                    status, calculated_at, reconciled_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'reconciled', CURRENT_TIMESTAMP,
                          CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT(date) DO UPDATE SET
                    warehouse_consumption_t=excluded.warehouse_consumption_t,
                    cppr_consumption_t=excluded.cppr_consumption_t,
                    polygon_consumption_t=excluded.polygon_consumption_t,
                    allocated_t=excluded.allocated_t, delta_t=excluded.delta_t,
                    status='reconciled', calculated_at=CURRENT_TIMESTAMP,
                    reconciled_at=CURRENT_TIMESTAMP, approved_at=NULL,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (date, warehouse, cppr, polygon, allocated, delta),
            )
            con.execute(
                """
                UPDATE daily_summaries SET total_acid_consumption_tons=?,
                    status=CASE WHEN status='approved' THEN 'draft' ELSE status END
                WHERE date=?
                """,
                (allocated, date),
            )
        return True

    def recalculate_and_store(self, date: str) -> Dict[str, Any]:
        level_errors = self.validate_acid_levels(date)
        if level_errors:
            with self.db.connect() as con:
                self._invalidate_day(con, date)
            return {
                "date": date,
                "warehouse_consumption_t": 0.0,
                "total_preliminary_t": 0.0,
                "allocation_method": "acid-meter-correction",
                "blocks": [],
                "level_errors": level_errors,
                "status": "incomplete_levels",
            }
        cppr_errors = self.validate_cppr_consumption(date)
        if cppr_errors:
            with self.db.connect() as con:
                self._invalidate_day(con, date)
            return {
                "date": date,
                "warehouse_consumption_t": self.calculate_warehouse_consumption(date),
                "cppr_consumption_t": 0.0,
                "polygon_consumption_t": 0.0,
                "total_preliminary_t": 0.0,
                "allocation_method": "acid-meter-correction",
                "blocks": [],
                "cppr_errors": cppr_errors,
                "status": "incomplete_cppr",
            }
        allocation = self.calculate_vr_share_allocation(date)
        self.store_acid_allocation(date, allocation)
        return allocation

    def get_acid_reconciliation_summary(self, date: str) -> Dict[str, Any]:
        warehouse = self.calculate_warehouse_consumption(date)
        cppr = sum(
            float(value or 0.0) for value in self.cppr_consumptions(date).values()
        )
        polygon = warehouse - cppr
        with self.db.connect() as con:
            row = con.execute(
                "SELECT COALESCE(SUM(acid_tons),0) AS distributed_t "
                "FROM acid_distribution WHERE date=?",
                (date,),
            ).fetchone()
            state = con.execute(
                "SELECT status FROM acid_day_status WHERE date=?", (date,)
            ).fetchone()
        distributed = float(row["distributed_t"] or 0.0)
        delta = polygon - distributed
        kpi = abs(delta) / polygon * 100 if polygon > 0 else 0.0
        return {
            "date": date,
            "warehouse_consumption_t": round(warehouse, 3),
            "cppr_consumption_t": round(cppr, 3),
            "polygon_consumption_t": round(polygon, 3),
            "distributed_t": round(distributed, 3),
            "delta_t": round(delta, 3),
            "kpi_delta_pct": round(kpi, 2),
            "status": state["status"] if state else "draft",
        }

    def validate_acid_levels(self, date: str) -> List[Dict[str, Any]]:
        errors: List[Dict[str, Any]] = []
        with self.db.connect() as con:
            missing = list(con.execute(
                """
                SELECT at.id, at.name FROM acid_tanks at
                JOIN acid_warehouses aw ON aw.id=at.warehouse_id
                LEFT JOIN acid_levels al ON al.tank_id=at.id AND al.date=?
                WHERE at.is_active=1 AND aw.status='active' AND al.id IS NULL
                ORDER BY aw.name, at.name
                """,
                (date,),
            ))
            for tank in missing:
                errors.append(
                    {
                        "tank_id": tank["id"],
                        "type": "missing_level",
                        "message": f"Не снят конечный уровень: {tank['name']}",
                    }
                )
            rows = list(con.execute("SELECT * FROM acid_levels WHERE date=?", (date,)))
            for row in rows:
                if _nz(row["level_begin_t"]) < 0 or _nz(row["level_end_t"]) < 0:
                    errors.append(
                        {
                            "tank_id": row["tank_id"],
                            "type": "negative_level",
                            "message": f"Отрицательный уровень в ёмкости {row['tank_id']}",
                        }
                    )
                capacity = con.execute(
                    "SELECT MAX(volume_m3) AS volume_m3 FROM tank_calibration WHERE tank_id=?",
                    (row["tank_id"],),
                ).fetchone()
                if capacity and capacity["volume_m3"] is not None:
                    limit = float(capacity["volume_m3"])
                    if _nz(row["level_begin_m3"]) > limit or _nz(row["level_end_m3"]) > limit:
                        errors.append(
                            {
                                "tank_id": row["tank_id"],
                                "type": "capacity_exceeded",
                                "message": f"Объём превышает градуировку ёмкости {row['tank_id']}",
                            }
                        )
        return errors

    # Compatibility helpers for the unfinished pipeline prototype.
    def get_acid_consumption_by_pipelines(self, date: str, block_id: int) -> Dict[str, Any]:
        from .pipeline import PipelineService

        return PipelineService(self.db).calculate_block_acid_consumption(date, block_id)

    def get_acid_pipeline_summary(self, date: str) -> Dict[str, Any]:
        with self.db.connect() as con:
            rows = list(
                con.execute(
                    """
                    SELECT ad.block_id, b.block_no, ad.acid_tons
                    FROM acid_distribution ad
                    JOIN blocks b ON b.id=ad.block_id
                    WHERE ad.date=? ORDER BY b.block_no
                    """,
                    (date,),
                )
            )
        return {
            "date": date,
            "total_consumption_t": round(sum(r["acid_tons"] for r in rows), 3),
            "blocks": rows,
            "status": "calculated" if rows else "no_data",
        }
