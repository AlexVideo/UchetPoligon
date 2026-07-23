from __future__ import annotations

import json
from datetime import date

from core.db.dao import Database, ValidationError
from core.services.well_order import WellOrderService


class StructureService:
    """Справочники и принадлежность блоков к производственной структуре."""

    _TABLES = {
        "warehouse": ("acid_warehouses", "acid_warehouse_id"),
        "flank": ("flanks", "flank_id"),
        "cell": ("vl_cells", "vl_cell_id"),
        "site": ("production_sites", "site_id"),
    }

    def __init__(self, db: Database):
        self.db = db
        self.well_order = WellOrderService(db)

    def list_items(self, kind: str) -> list[dict]:
        table, column = self._resolve(kind)
        order = "sort_order, name" if kind != "warehouse" else "name"
        fields = "id, name, location, capacity_m3" if kind == "warehouse" else "id, name"
        with self.db.connect() as con:
            return list(
                con.execute(
                    f"""
                    SELECT {fields},
                           (SELECT GROUP_CONCAT(b.block_no, ', ')
                            FROM blocks b
                            WHERE b.{column}={table}.id
                              AND COALESCE(b.status,'active')='active'
                           ) AS block_names
                    FROM {table} WHERE status='active' ORDER BY {order}
                    """
                )
            )

    def list_blocks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(
                con.execute(
                    """
                    SELECT b.id, b.block_no, COALESCE(f.name, b.flank) AS flank,
                           b.flank_id, b.acid_warehouse_id, b.vl_cell_id, b.site_id,
                           b.vr_pipelines_count, b.acid_pipelines_count,
                           b.shape_geojson,
                           (SELECT COUNT(*) FROM wells w
                            WHERE w.block_id=b.id AND w.status='active') AS well_count,
                           aw.name AS warehouse_name,
                           vc.name AS cell_name,
                           ps.name AS site_name
                    FROM blocks b
                    LEFT JOIN flanks f ON f.id=b.flank_id
                    LEFT JOIN acid_warehouses aw ON aw.id=b.acid_warehouse_id
                    LEFT JOIN vl_cells vc ON vc.id=b.vl_cell_id
                    LEFT JOIN production_sites ps ON ps.id=b.site_id
                    WHERE COALESCE(b.status, 'active')='active'
                    ORDER BY b.dashboard_order, b.block_no
                    """
                )
            )

    def add_block(self, block_no: str, collector_count: int = 2) -> int:
        block_no = (block_no or "").strip()
        if not block_no:
            raise ValidationError("Наименование блока не может быть пустым")
        if collector_count <= 0:
            raise ValidationError("Количество коллекторов должно быть больше нуля")
        with self.db.connect() as con:
            block_id = int(con.execute(
                """
                INSERT INTO blocks(
                    block_no, vr_pipelines_count, acid_pipelines_count,
                    status, dashboard_order
                ) VALUES (?, ?, ?, 'active',
                    (SELECT COALESCE(MAX(dashboard_order),0)+1 FROM blocks))
                """,
                (block_no, collector_count, collector_count),
            ).lastrowid)
        self.set_block_collector_count(block_id, collector_count)
        return block_id

    def rename_block(self, block_id: int, block_no: str) -> None:
        block_no = (block_no or "").strip()
        if not block_no:
            raise ValidationError("Наименование блока не может быть пустым")
        with self.db.connect() as con:
            con.execute("UPDATE blocks SET block_no=? WHERE id=?", (block_no, block_id))

    def delete_block(self, block_id: int) -> None:
        with self.db.connect() as con:
            con.execute(
                "UPDATE blocks SET status='inactive', dashboard_hidden=1 WHERE id=?",
                (block_id,),
            )

    def set_block_collector_count(self, block_id: int, count: int) -> None:
        if count <= 0:
            raise ValidationError("Количество коллекторов должно быть больше нуля")
        with self.db.connect() as con:
            for number in range(1, count + 1):
                vr = con.execute(
                    "SELECT id FROM vr_pipelines WHERE block_id=? AND pipeline_no=?",
                    (block_id, number),
                ).fetchone()
                if vr:
                    vr_id = vr["id"]
                    con.execute("UPDATE vr_pipelines SET is_active=1 WHERE id=?", (vr_id,))
                else:
                    vr_id = con.execute(
                        """
                        INSERT INTO vr_pipelines(block_id,pipeline_no,name,is_active)
                        VALUES (?,?,?,1)
                        """,
                        (block_id, number, f"ВР-{number}"),
                    ).lastrowid
                acid = con.execute(
                    "SELECT id FROM acid_pipelines WHERE block_id=? AND pipeline_no=?",
                    (block_id, number),
                ).fetchone()
                if acid:
                    con.execute(
                        "UPDATE acid_pipelines SET is_active=1,vr_pipeline_id=? WHERE id=?",
                        (vr_id, acid["id"]),
                    )
                else:
                    con.execute(
                        """
                        INSERT INTO acid_pipelines(
                            block_id,pipeline_no,vr_pipeline_id,name,is_active
                        ) VALUES (?,?,?,?,1)
                        """,
                        (block_id, number, vr_id, f"К-{number}"),
                    )
            con.execute(
                "UPDATE acid_pipelines SET is_active=0 WHERE block_id=? AND pipeline_no>?",
                (block_id, count),
            )
            con.execute(
                "UPDATE vr_pipelines SET is_active=0 WHERE block_id=? AND pipeline_no>?",
                (block_id, count),
            )
            con.execute(
                """
                UPDATE blocks SET vr_pipelines_count=?, acid_pipelines_count=?,
                    updated_at=CURRENT_TIMESTAMP WHERE id=?
                """,
                (count, count, block_id),
            )

    def get_coordinate_system(self) -> str:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT value FROM app_meta WHERE key='coordinate_system'"
            ).fetchone()
        return (row["value"] if row else "") or ""

    def set_coordinate_system(self, value: str) -> None:
        with self.db.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO app_meta(key,value) VALUES ('coordinate_system',?)",
                ((value or "").strip(),),
            )

    def update_block_geometry(
        self, block_id: int, geojson_text: str | None, _coord_sys: str | None = None
    ) -> None:
        text = (geojson_text or "").strip()
        if text:
            try:
                geometry = json.loads(text)
            except json.JSONDecodeError as error:
                raise ValidationError(f"Некорректный GeoJSON: {error}") from error
            if geometry.get("type") not in ("Polygon", "MultiPolygon"):
                raise ValidationError("Граница блока должна быть Polygon или MultiPolygon")
            text = json.dumps(geometry, ensure_ascii=False, separators=(",", ":"))
        with self.db.connect() as con:
            con.execute(
                "UPDATE blocks SET shape_geojson=? WHERE id=?",
                (text or None, block_id),
            )

    def list_wells(self, block_id: int) -> list[dict]:
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                SELECT w.id,w.well_no,
                       COALESCE(NULLIF(w.current_mode,''),w.type) AS mode,
                       w.diameter_mm,w.filter_from_m,w.filter_to_m,
                       w.coord_x,w.coord_y,w.coord_z,
                       vp.id AS vr_pipeline_id,vp.name AS vr_pipeline_name
                FROM wells w
                LEFT JOIN well_pipeline_connections wpc
                  ON wpc.well_id=w.id AND wpc.disconnection_date IS NULL
                LEFT JOIN vr_pipelines vp ON vp.id=wpc.vr_pipeline_id
                WHERE w.block_id=? AND w.status='active'
                """,
                (block_id,),
            ))
        return self.well_order.sort_mixed_rows(rows, block_id)

    def list_block_collectors(self, block_id: int) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT id,name,pipeline_no FROM vr_pipelines
                WHERE block_id=? AND is_active=1 ORDER BY pipeline_no
                """,
                (block_id,),
            ))

    def add_well(
        self, block_id: int, well_no: str, mode: str,
        diameter_mm: float | None = None, filter_from_m: float | None = None,
        filter_to_m: float | None = None, coord_x: float | None = None,
        coord_y: float | None = None, coord_z: float | None = None,
        coord_sys: str | None = None, vr_pipeline_id: int | None = None,
    ) -> int:
        well_no = (well_no or "").strip()
        mode = (mode or "").upper()
        if not well_no or mode not in ("PR", "VR"):
            raise ValidationError("Укажите наименование и тип скважины ПР/ВР")
        if mode == "VR" and vr_pipeline_id is None:
            raise ValidationError("Скважину ВР необходимо назначить коллектору ВР")
        with self.db.connect() as con:
            well_id = int(con.execute(
                """
                INSERT INTO wells(
                    block_id,well_no,type,current_mode,diameter_mm,
                    filter_from_m,filter_to_m,coord_x,coord_y,coord_z,
                    coord_sys,status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,'active')
                """,
                (
                    block_id,well_no,mode,mode,diameter_mm,filter_from_m,
                    filter_to_m,coord_x,coord_y,coord_z,None,
                ),
            ).lastrowid)
            con.execute(
                """
                INSERT INTO well_pipeline_connections(
                    well_id,vr_pipeline_id,acid_pipeline_id,connection_date,mode
                ) VALUES (?,?,NULL,?,?)
                """,
                (well_id, vr_pipeline_id, date.today().isoformat(), mode),
            )
            return well_id

    def update_well(
        self, well_id: int, diameter_mm: float | None,
        filter_from_m: float | None, filter_to_m: float | None,
        coord_x: float | None, coord_y: float | None, coord_z: float | None,
        _coord_sys: str | None = None,
    ) -> None:
        if (
            filter_from_m is not None and filter_to_m is not None
            and filter_from_m > filter_to_m
        ):
            raise ValidationError("Начало фильтра не может быть ниже его окончания")
        with self.db.connect() as con:
            con.execute(
                """
                UPDATE wells SET diameter_mm=?,filter_from_m=?,filter_to_m=?,
                    coord_x=?,coord_y=?,coord_z=?,coord_sys=NULL WHERE id=?
                """,
                (
                    diameter_mm,filter_from_m,filter_to_m,coord_x,coord_y,
                    coord_z,well_id,
                ),
            )

    def delete_well(self, well_id: int) -> None:
        with self.db.connect() as con:
            con.execute("UPDATE wells SET status='inactive' WHERE id=?", (well_id,))
            con.execute(
                """
                UPDATE well_pipeline_connections
                SET disconnection_date=COALESCE(disconnection_date,?)
                WHERE well_id=? AND disconnection_date IS NULL
                """,
                (date.today().isoformat(), well_id),
            )

    def map_feature_collection(self) -> dict:
        """Готовый GeoJSON FeatureCollection для будущего экрана карты."""
        features: list[dict] = []
        with self.db.connect() as con:
            blocks = list(con.execute(
                """
                SELECT id,block_no,shape_geojson
                FROM blocks
                WHERE COALESCE(status,'active')='active' AND shape_geojson IS NOT NULL
                """
            ))
            wells = list(con.execute(
                """
                SELECT w.id,w.well_no,w.block_id,b.block_no,
                       COALESCE(NULLIF(w.current_mode,''),w.type) AS mode,
                       w.coord_x,w.coord_y,w.coord_z,w.diameter_mm,
                       w.filter_from_m,w.filter_to_m
                FROM wells w JOIN blocks b ON b.id=w.block_id
                WHERE w.status='active' AND w.coord_x IS NOT NULL
                  AND w.coord_y IS NOT NULL
                """
            ))
        for block in blocks:
            try:
                geometry = json.loads(block["shape_geojson"])
            except (TypeError, json.JSONDecodeError):
                continue
            features.append({
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "entity": "block", "id": block["id"],
                    "name": block["block_no"],
                },
            })
        for well in wells:
            coordinates = [well["coord_x"], well["coord_y"]]
            if well["coord_z"] is not None:
                coordinates.append(well["coord_z"])
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": coordinates},
                "properties": {
                    "entity": "well", "id": well["id"],
                    "name": well["well_no"], "block_id": well["block_id"],
                    "block": well["block_no"], "mode": well["mode"],
                    "diameter_mm": well["diameter_mm"],
                    "filter_from_m": well["filter_from_m"],
                    "filter_to_m": well["filter_to_m"],
                },
            })
        result = {"type": "FeatureCollection", "features": features}
        coordinate_system = self.get_coordinate_system()
        if coordinate_system:
            result["coordinate_system"] = coordinate_system
        return result

    def list_map_annotations(self) -> list[dict]:
        """Пользовательские линии, полигоны и подписи поверх карты."""
        with self.db.connect() as con:
            rows = list(con.execute(
                """SELECT id,kind,geometry_json,text,color,line_width,fill_alpha
                   FROM map_annotations ORDER BY id"""
            ))
        result = []
        for row in rows:
            try:
                geometry = json.loads(row["geometry_json"])
            except (TypeError, json.JSONDecodeError):
                continue
            result.append({**row, "geometry": geometry})
        return result

    def add_map_annotation(
        self, kind: str, coordinates: list[list[float]], text: str = "",
        color: str = "#a7c7ff", line_width: float = 2.0,
        fill_alpha: int = 35,
    ) -> int:
        if kind not in {"polyline", "polygon", "text"}:
            raise ValueError("Неизвестный тип объекта карты")
        minimum = {"polyline": 2, "polygon": 3, "text": 1}[kind]
        if len(coordinates) < minimum:
            raise ValueError(f"Для объекта типа {kind} нужно не менее {minimum} точек")
        if kind == "text" and not text.strip():
            raise ValueError("Введите текст подписи")
        geometry = {"type": kind, "coordinates": coordinates}
        with self.db.connect() as con:
            return con.execute(
                """INSERT INTO map_annotations(
                       kind,geometry_json,text,color,line_width,fill_alpha
                   ) VALUES (?,?,?,?,?,?)""",
                (kind, json.dumps(geometry, ensure_ascii=False), text.strip(), color,
                 float(line_width), int(fill_alpha)),
            ).lastrowid

    def delete_map_annotation(self, annotation_id: int) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM map_annotations WHERE id=?", (annotation_id,))

    def list_tanks(self) -> list[dict]:
        with self.db.connect() as con:
            return list(con.execute(
                """
                SELECT at.id, at.name, at.warehouse_id, aw.name AS warehouse_name,
                       COALESCE(at.capacity_m3, (
                           SELECT MAX(tc.volume_m3) FROM tank_calibration tc
                           WHERE tc.tank_id=at.id
                       ), at.capacity_t/1.82, 300.0) AS capacity_m3,
                       COALESCE(at.height_cm, 600) AS height_cm,
                       (SELECT COUNT(*) FROM tank_calibration tc
                        WHERE tc.tank_id=at.id) AS calibration_points,
                       (SELECT MAX(tc.cm) FROM tank_calibration tc
                        WHERE tc.tank_id=at.id) AS calibration_max_cm,
                       (SELECT MAX(tc.volume_m3) FROM tank_calibration tc
                        WHERE tc.tank_id=at.id) AS calibration_max_m3
                FROM acid_tanks at
                LEFT JOIN acid_warehouses aw ON aw.id=at.warehouse_id
                WHERE at.is_active=1
                ORDER BY aw.name, at.name
                """
            ))

    def add_tank(
        self, name: str, warehouse_id: int, capacity_m3: float = 300.0,
        height_cm: int = 600,
    ) -> int:
        name = (name or "").strip()
        if not name:
            raise ValidationError("Наименование ёмкости не может быть пустым")
        if warehouse_id is None:
            raise ValidationError("Для ёмкости необходимо выбрать ССК")
        if capacity_m3 <= 0 or height_cm <= 0:
            raise ValidationError("Объём и высота ёмкости должны быть больше нуля")
        with self.db.connect() as con:
            existing = con.execute(
                "SELECT id FROM acid_tanks WHERE name=?", (name,)
            ).fetchone()
            if existing:
                tank_id = int(existing["id"])
                con.execute(
                    """
                    UPDATE acid_tanks SET warehouse_id=?, capacity_m3=?,
                        capacity_t=?, height_cm=?, is_active=1 WHERE id=?
                    """,
                    (warehouse_id, capacity_m3, capacity_m3 * 1.82, height_cm, tank_id),
                )
            else:
                tank_id = int(con.execute(
                    """
                    INSERT INTO acid_tanks(
                        name, warehouse_id, capacity_m3, capacity_t,
                        height_cm, is_active
                    ) VALUES (?, ?, ?, ?, ?, 1)
                    """,
                    (name, warehouse_id, capacity_m3, capacity_m3 * 1.82, height_cm),
                ).lastrowid)
            calibration_count = con.execute(
                "SELECT COUNT(*) AS n FROM tank_calibration WHERE tank_id=?",
                (tank_id,),
            ).fetchone()["n"]
            if not calibration_count:
                con.executemany(
                    """
                    INSERT INTO tank_calibration(tank_id,cm,tons,volume_m3)
                    VALUES (?,?,?,?)
                    """,
                    (
                        (
                            tank_id, cm,
                            capacity_m3 * cm / height_cm * 1.82,
                            capacity_m3 * cm / height_cm,
                        )
                        for cm in range(height_cm + 1)
                    ),
                )
            return tank_id

    def rename_tank(self, tank_id: int, name: str) -> None:
        name = (name or "").strip()
        if not name:
            raise ValidationError("Наименование ёмкости не может быть пустым")
        with self.db.connect() as con:
            con.execute("UPDATE acid_tanks SET name=? WHERE id=?", (name, tank_id))

    def move_tank(self, tank_id: int, warehouse_id: int) -> None:
        if warehouse_id is None:
            raise ValidationError("Необходимо выбрать ССК")
        with self.db.connect() as con:
            con.execute(
                "UPDATE acid_tanks SET warehouse_id=? WHERE id=?",
                (warehouse_id, tank_id),
            )

    def update_tank_parameters(
        self, tank_id: int, capacity_m3: float, height_cm: int
    ) -> None:
        if capacity_m3 <= 0 or height_cm <= 0:
            raise ValidationError("Объём и высота ёмкости должны быть больше нуля")
        with self.db.connect() as con:
            con.execute(
                """
                UPDATE acid_tanks SET capacity_m3=?, capacity_t=?, height_cm=?
                WHERE id=?
                """,
                (capacity_m3, capacity_m3 * 1.82, height_cm, tank_id),
            )

    def delete_tank(self, tank_id: int) -> None:
        with self.db.connect() as con:
            con.execute("UPDATE acid_tanks SET is_active=0 WHERE id=?", (tank_id,))

    def add_item(self, kind: str, name: str) -> int:
        table, _column = self._resolve(kind)
        name = (name or "").strip()
        if not name:
            raise ValidationError("Наименование не может быть пустым")
        with self.db.connect() as con:
            existing = con.execute(
                f"SELECT id FROM {table} WHERE name=?", (name,)
            ).fetchone()
            if existing:
                con.execute(
                    f"UPDATE {table} SET status='active' WHERE id=?", (existing["id"],)
                )
                return int(existing["id"])
            if kind == "cell":
                cur = con.execute(
                    "INSERT INTO vl_cells(name, sort_order) "
                    "VALUES (?, (SELECT COALESCE(MAX(sort_order),0)+1 FROM vl_cells))",
                    (name,),
                )
            elif kind in ("site", "flank"):
                cur = con.execute(
                    f"INSERT INTO {table}(name, sort_order) "
                    f"VALUES (?, (SELECT COALESCE(MAX(sort_order),0)+1 FROM {table}))",
                    (name,),
                )
            else:
                cur = con.execute(
                    "INSERT INTO acid_warehouses(name, status) VALUES (?, 'active')", (name,)
                )
            return int(cur.lastrowid)

    def rename_item(self, kind: str, item_id: int, name: str) -> None:
        table, _column = self._resolve(kind)
        name = (name or "").strip()
        if not name:
            raise ValidationError("Наименование не может быть пустым")
        with self.db.connect() as con:
            if kind == "cell":
                con.execute(
                    "UPDATE vl_cells SET name=? WHERE id=?", (name, item_id),
                )
                con.execute(
                    """
                    UPDATE blocks SET cell=?, vl=?, updated_at=CURRENT_TIMESTAMP
                    WHERE vl_cell_id=?
                    """,
                    (name, "", item_id),
                )
            elif kind == "flank":
                con.execute("UPDATE flanks SET name=? WHERE id=?", (name, item_id))
                con.execute(
                    "UPDATE blocks SET flank=?, updated_at=CURRENT_TIMESTAMP WHERE flank_id=?",
                    (name, item_id),
                )
            else:
                con.execute(f"UPDATE {table} SET name=? WHERE id=?", (name, item_id))

    def update_warehouse_parameters(
        self, warehouse_id: int, location: str, capacity_m3: float | None
    ) -> None:
        if capacity_m3 is not None and capacity_m3 <= 0:
            raise ValidationError("Вместимость ССК должна быть больше нуля")
        with self.db.connect() as con:
            con.execute(
                "UPDATE acid_warehouses SET location=?, capacity_m3=? WHERE id=?",
                ((location or "").strip(), capacity_m3, warehouse_id),
            )

    def delete_item(self, kind: str, item_id: int) -> None:
        table, column = self._resolve(kind)
        with self.db.connect() as con:
            con.execute(f"UPDATE blocks SET {column}=NULL WHERE {column}=?", (item_id,))
            if kind == "cell":
                con.execute(
                    "UPDATE blocks SET cell='', vl='', updated_at=CURRENT_TIMESTAMP "
                    "WHERE vl_cell_id IS NULL AND cell=(SELECT name FROM vl_cells WHERE id=?)",
                    (item_id,),
                )
            if kind == "flank":
                con.execute(
                    "UPDATE blocks SET flank='', updated_at=CURRENT_TIMESTAMP "
                    "WHERE flank_id IS NULL AND flank=(SELECT name FROM flanks WHERE id=?)",
                    (item_id,),
                )
            if kind == "warehouse":
                con.execute("UPDATE acid_tanks SET is_active=0 WHERE warehouse_id=?", (item_id,))
            con.execute(f"UPDATE {table} SET status='inactive' WHERE id=?", (item_id,))

    def assign_block(
        self,
        block_id: int,
        warehouse_id: int | None,
        cell_id: int | None,
        site_id: int | None,
        flank_id: int | None = None,
    ) -> None:
        with self.db.connect() as con:
            cell = (
                con.execute("SELECT name FROM vl_cells WHERE id=?", (cell_id,)).fetchone()
                if cell_id is not None
                else None
            )
            flank = (
                con.execute("SELECT name FROM flanks WHERE id=?", (flank_id,)).fetchone()
                if flank_id is not None
                else None
            )
            con.execute(
                """
                UPDATE blocks
                SET acid_warehouse_id=?, vl_cell_id=?, site_id=?, flank_id=?,
                    cell=?, vl=?, flank=?,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
                """,
                (
                    warehouse_id,
                    cell_id,
                    site_id,
                    flank_id,
                    cell["name"] if cell else "",
                    "",
                    flank["name"] if flank else "",
                    block_id,
                ),
            )

    def _resolve(self, kind: str) -> tuple[str, str]:
        if kind not in self._TABLES:
            raise ValueError(f"Неизвестный справочник: {kind}")
        return self._TABLES[kind]
