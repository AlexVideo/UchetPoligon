from __future__ import annotations

import math
from collections import defaultdict

from core.db.dao import Database, ValidationError
from core.services.well_order import WellOrderService


class BlockOverviewService:
    DEFAULT_ROW_COLORS = {
        "kg_day": "#2D2D30", "kg_h": "#2D2D30", "metal": "#2D2D30",
        "radius": "#2D2D30", "acid": "#2D2D30", "solution": "#2D2D30",
        "regulation": "#2D2D30", "well": "#174C35",
    }
    ROW_LABELS = {
        "PR": {
            "kg_day": "Добыча за последние сутки, кг",
            "kg_h": "Добыча, кг/ч",
            "metal": "Содержание, мг/л",
            "regulation": "Регламент ПР, м³/ч",
            "well": "Скважина ПР",
        },
        "VR": {
            "radius": "Радиус растекания, м",
            "acid": "Подано кислоты расчётно, т",
            "solution": "Подано раствора всего, м³",
            "regulation": "Регламент ВР, м³/ч",
            "well": "Скважина ВР",
        },
    }
    def __init__(self, db: Database):
        self.db = db
        self.order = WellOrderService(db)

    def list_blocks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """SELECT id,block_no FROM blocks
                   WHERE COALESCE(status,'active')='active'
                   ORDER BY dashboard_order,block_no"""
            ))

    def get_porosity(self) -> float:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT value FROM app_meta WHERE key='formation_porosity'"
            ).fetchone()
        return float(row["value"] if row else 0.23)

    def set_porosity(self, value: float) -> None:
        if not 0 < value < 1:
            raise ValidationError("Пористость должна быть больше 0 и меньше 1")
        with self.db.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO app_meta(key,value) VALUES ('formation_porosity',?)",
                (f"{value:.4f}",),
            )

    def grid_settings(self, context: str) -> dict:
        if context not in self.ROW_LABELS:
            raise ValidationError("Неизвестная вкладка обзора")
        with self.db.connect() as con:
            grid = con.execute(
                "SELECT column_width,data_font_size FROM block_overview_grid_settings WHERE context=?",
                (context,),
            ).fetchone()
            rows = list(con.execute(
                """SELECT row_key,visible,orientation,font_size,color,sort_order
                   FROM block_overview_row_settings WHERE context=? ORDER BY sort_order""",
                (context,),
            ))
        settings = []
        by_key = {row["row_key"]: row for row in rows}
        for order, (key, label) in enumerate(self.ROW_LABELS[context].items(), 1):
            row = by_key.get(key) or {}
            settings.append({
                "row_key": key, "label": label,
                "visible": bool(row.get("visible", 1)),
                "orientation": row.get("orientation", "horizontal"),
                "font_size": int(row.get("font_size", 8)),
                "color": row.get("color", "#2D2D30"),
                "default_color": self.DEFAULT_ROW_COLORS.get(key, "#2D2D30"),
                "sort_order": int(row.get("sort_order", order)),
            })
        return {
            "column_width": int(grid["column_width"] if grid else 60),
            "data_font_size": int(grid["data_font_size"] if grid else 9),
            "rows": settings,
        }

    def save_grid_settings(
        self, context: str, column_width: int, rows: list[dict],
        data_font_size: int | None = None,
    ) -> None:
        if context not in self.ROW_LABELS:
            raise ValidationError("Неизвестная вкладка обзора")
        if not 36 <= int(column_width) <= 240:
            raise ValidationError("Ширина столбца должна быть от 36 до 240 пикселей")
        expected = set(self.ROW_LABELS[context])
        if {row["row_key"] for row in rows} != expected:
            raise ValidationError("Набор строк заголовка повреждён")
        with self.db.connect() as con:
            if data_font_size is None:
                current = con.execute(
                    "SELECT data_font_size FROM block_overview_grid_settings WHERE context=?",
                    (context,),
                ).fetchone()
                data_font_size = int(current["data_font_size"] if current else 9)
            if not 6 <= int(data_font_size) <= 24:
                raise ValidationError("Размер шрифта данных должен быть от 6 до 24")
            con.execute(
                """INSERT OR REPLACE INTO block_overview_grid_settings
                   (context,column_width,data_font_size) VALUES (?,?,?)""",
                (context, int(column_width), int(data_font_size)),
            )
            for order, row in enumerate(rows, 1):
                con.execute(
                    """INSERT OR REPLACE INTO block_overview_row_settings
                       (context,row_key,visible,orientation,font_size,color,sort_order)
                       VALUES (?,?,?,?,?,?,?)""",
                    (context, row["row_key"], int(bool(row["visible"])),
                     row["orientation"], int(row["font_size"]), row["color"], order),
                )

    def block_info(self, block_id: int) -> dict:
        with self.db.connect() as con:
            row = con.execute(
                """SELECT b.id,b.block_no,COALESCE(f.name,b.flank) flank,
                          aw.name warehouse,vc.name cell,ps.name site
                   FROM blocks b
                   LEFT JOIN flanks f ON f.id=b.flank_id
                   LEFT JOIN acid_warehouses aw ON aw.id=b.acid_warehouse_id
                   LEFT JOIN vl_cells vc ON vc.id=b.vl_cell_id
                   LEFT JOIN production_sites ps ON ps.id=b.site_id
                   WHERE b.id=?""", (block_id,)
            ).fetchone()
        return row or {}

    def pr_summary(self, block_id: int) -> list[dict]:
        with self.db.connect() as con:
            rows = list(con.execute(
                """SELECT w.id,w.well_no,'PR' mode,
                          (SELECT target_m3h FROM well_regulation_history wr
                           WHERE wr.well_id=w.id ORDER BY effective_date DESC,id DESC LIMIT 1) regulation,
                          COUNT(dr.id) days_count,
                          MIN(dr.date) first_date,MAX(dr.date) last_date,
                          AVG(NULLIF(dr.daily_pr_debit_m3h,0)) avg_rate,
                          MIN(NULLIF(dr.daily_pr_debit_m3h,0)) min_rate,
                          MAX(NULLIF(dr.daily_pr_debit_m3h,0)) max_rate,
                          COALESCE(SUM(MAX(COALESCE(dr.pr_counter_curr,0)-COALESCE(dr.pr_counter_prev_eff,0),0)),0) total_volume,
                          (SELECT dr2.daily_pr_debit_m3h FROM daily_readings dr2
                           WHERE dr2.well_id=w.id AND dr2.daily_pr_debit_m3h IS NOT NULL
                           ORDER BY dr2.date DESC,dr2.id DESC LIMIT 1) last_rate,
                          (SELECT MAX(COALESCE(dr2.pr_counter_curr,0)-COALESCE(dr2.pr_counter_prev_eff,0),0)
                           FROM daily_readings dr2 WHERE dr2.well_id=w.id
                           ORDER BY dr2.date DESC,dr2.id DESC LIMIT 1) last_volume,
                          (SELECT ma.metal_mg_l FROM metal_analyses ma
                           WHERE ma.well_id=w.id AND ma.metal_mg_l IS NOT NULL
                           ORDER BY ma.date DESC,ma.id DESC LIMIT 1) metal,
                          (SELECT ma.ph FROM metal_analyses ma
                           WHERE ma.well_id=w.id AND ma.ph IS NOT NULL
                           ORDER BY ma.date DESC,ma.id DESC LIMIT 1) ph,
                          (SELECT ma.date FROM metal_analyses ma
                           WHERE ma.well_id=w.id AND ma.metal_mg_l IS NOT NULL
                           ORDER BY ma.date DESC,ma.id DESC LIMIT 1) analysis_date
                   FROM wells w LEFT JOIN daily_readings dr ON dr.well_id=w.id
                   WHERE w.block_id=? AND w.status='active'
                     AND COALESCE(NULLIF(w.current_mode,''),w.type)='PR'
                   GROUP BY w.id,w.well_no""", (block_id,)
            ))
        for row in rows:
            metal = row.get("metal")
            row["kg_h"] = (row.get("last_rate") or 0) * metal / 1000 if metal is not None else None
            row["kg_day"] = (row.get("last_volume") or 0) * metal / 1000 if metal is not None else None
            row["kg_total"] = (row.get("total_volume") or 0) * metal / 1000 if metal is not None else None
        return self.order.sort_rows(rows, "overview_pr", block_id)

    def vr_summary(self, block_id: int) -> list[dict]:
        porosity = self.get_porosity()
        with self.db.connect() as con:
            rows = list(con.execute(
                """SELECT w.id,w.well_no,'VR' mode,w.filter_from_m,w.filter_to_m,
                          vp.name collector,ap.id acid_pipeline_id,
                          (SELECT target_m3h FROM well_regulation_history wr
                           WHERE wr.well_id=w.id ORDER BY effective_date DESC,id DESC LIMIT 1) regulation,
                          (SELECT target_gpl FROM collector_regulation_history cr
                           WHERE cr.acid_pipeline_id=ap.id
                           ORDER BY effective_date DESC,id DESC LIMIT 1) acidity,
                          COUNT(dr.id) days_count,MIN(dr.date) first_date,MAX(dr.date) last_date,
                          AVG(NULLIF(dr.daily_vr_injectivity_m3h,0)) avg_rate,
                          MIN(NULLIF(dr.daily_vr_injectivity_m3h,0)) min_rate,
                          MAX(NULLIF(dr.daily_vr_injectivity_m3h,0)) max_rate,
                          COALESCE(SUM(COALESCE(dr.vr_volume_m3,0)),0) total_volume,
                          (SELECT dr2.daily_vr_injectivity_m3h FROM daily_readings dr2
                           WHERE dr2.well_id=w.id AND dr2.daily_vr_injectivity_m3h IS NOT NULL
                           ORDER BY dr2.date DESC,dr2.id DESC LIMIT 1) last_rate
                   FROM wells w
                   LEFT JOIN well_pipeline_connections c ON c.well_id=w.id AND c.disconnection_date IS NULL
                   LEFT JOIN vr_pipelines vp ON vp.id=c.vr_pipeline_id
                   LEFT JOIN acid_pipelines ap ON ap.id=c.acid_pipeline_id
                   LEFT JOIN daily_readings dr ON dr.well_id=w.id
                   WHERE w.block_id=? AND w.status='active'
                     AND COALESCE(NULLIF(w.current_mode,''),w.type)='VR'
                   GROUP BY w.id,w.well_no""", (block_id,)
            ))
        for row in rows:
            length = None
            if row.get("filter_from_m") is not None and row.get("filter_to_m") is not None:
                length = abs(float(row["filter_to_m"]) - float(row["filter_from_m"]))
            row["filter_length"] = length
            row["acid_t"] = (row.get("total_volume") or 0) * (row.get("acidity") or 0) / 1000
            row["radius_m"] = (
                math.sqrt(row["total_volume"] / (math.pi * length * porosity))
                if length and row.get("total_volume") else None
            )
        return self.order.sort_rows(rows, "overview_vr", block_id)

    def daily_totals(self, block_id: int) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """SELECT dr.date,
                          SUM(CASE WHEN COALESCE(NULLIF(w.current_mode,''),w.type)='PR'
                              THEN MAX(COALESCE(dr.pr_counter_curr,0)-COALESCE(dr.pr_counter_prev_eff,0),0) ELSE 0 END) pr_m3,
                          SUM(CASE WHEN COALESCE(NULLIF(w.current_mode,''),w.type)='VR'
                              THEN COALESCE(dr.vr_volume_m3,0) ELSE 0 END) vr_m3,
                          AVG(CASE WHEN COALESCE(NULLIF(w.current_mode,''),w.type)='PR'
                              THEN dr.daily_pr_debit_m3h END) pr_rate,
                          AVG(CASE WHEN COALESCE(NULLIF(w.current_mode,''),w.type)='VR'
                              THEN dr.daily_vr_injectivity_m3h END) vr_rate,
                          COALESCE((SELECT acid_tons FROM acid_distribution ad
                                    WHERE ad.block_id=? AND ad.date=dr.date),0) acid_t
                   FROM daily_readings dr JOIN wells w ON w.id=dr.well_id
                   WHERE dr.block_id=? GROUP BY dr.date ORDER BY dr.date DESC""",
                (block_id, block_id),
            ))

    def history_matrix(self, block_id: int, well_type: str) -> tuple[list[dict], list[str], list[list]]:
        context = "overview_pr" if well_type == "PR" else "overview_vr"
        wells = self.order.list_wells(block_id, context, well_type)
        ids = [int(row["id"]) for row in wells]
        by_date: dict[str, dict[int, float | None]] = defaultdict(dict)
        with self.db.connect() as con:
            for row in con.execute(
                """SELECT dr.date,dr.well_id,dr.daily_pr_debit_m3h,dr.daily_vr_injectivity_m3h
                   FROM daily_readings dr JOIN wells w ON w.id=dr.well_id
                   WHERE dr.block_id=? AND COALESCE(NULLIF(w.current_mode,''),w.type)=?
                   ORDER BY dr.date DESC""", (block_id, well_type)
            ):
                by_date[row["date"]][int(row["well_id"])] = (
                    row["daily_pr_debit_m3h"] if well_type == "PR"
                    else row["daily_vr_injectivity_m3h"]
                )
        dates = sorted(by_date, reverse=True)
        matrix = [[day, *[by_date[day].get(well_id) for well_id in ids]] for day in dates]
        return wells, dates, matrix

    def totals(self, block_id: int) -> dict:
        pr = self.pr_summary(block_id)
        vr = self.vr_summary(block_id)
        daily = self.daily_totals(block_id)
        return {
            "pr_count": len(pr), "vr_count": len(vr),
            "pr_m3": sum(row.get("total_volume") or 0 for row in pr),
            "vr_m3": sum(row.get("total_volume") or 0 for row in vr),
            "metal_kg": sum(row.get("kg_total") or 0 for row in pr),
            "acid_t": sum(row.get("acid_t") or 0 for row in vr),
            "first_date": daily[-1]["date"] if daily else None,
            "last_date": daily[0]["date"] if daily else None,
        }
