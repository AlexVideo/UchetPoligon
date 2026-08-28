from __future__ import annotations

import json
import math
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

    BULK_WELL_FIELDS = (
        ("coord_y", "Y"),
        ("coord_x", "X"),
        ("coord_z", "Z"),
        ("depth_m", "глубина"),
        ("filter_from_m", "верх фильтра"),
        ("filter_to_m", "низ фильтра"),
    )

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
                       w.diameter_mm,w.depth_m,w.filter_from_m,w.filter_to_m,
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
        depth_m: float | None = None,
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
                    block_id,well_no,type,current_mode,diameter_mm,depth_m,
                    filter_from_m,filter_to_m,coord_x,coord_y,coord_z,
                    coord_sys,status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'active')
                """,
                (
                    block_id,well_no,mode,mode,diameter_mm,depth_m,filter_from_m,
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
        _coord_sys: str | None = None, depth_m: float | None = None,
    ) -> None:
        if (
            filter_from_m is not None and filter_to_m is not None
            and filter_from_m > filter_to_m
        ):
            raise ValidationError("Начало фильтра не может быть ниже его окончания")
        with self.db.connect() as con:
            con.execute(
                """
                UPDATE wells SET diameter_mm=?,depth_m=?,filter_from_m=?,filter_to_m=?,
                    coord_x=?,coord_y=?,coord_z=?,coord_sys=NULL WHERE id=?
                """,
                (
                    diameter_mm,depth_m,filter_from_m,filter_to_m,coord_x,coord_y,
                    coord_z,well_id,
                ),
            )

    @staticmethod
    def parse_bulk_well_table(text: str) -> list[dict]:
        """Parse tab-separated rows copied from Excel in AutoCAD Y, X order."""
        rows: list[dict] = []
        source_lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for source_row, line in enumerate(source_lines, 1):
            if not line.strip():
                continue
            cells = [cell.strip() for cell in line.split("\t")]
            if not rows and len(cells) >= 2:
                first, second = cells[0].casefold(), cells[1].casefold()
                if "блок" in first and "скваж" in second:
                    continue
            if len(cells) > 8 and any(cell for cell in cells[8:]):
                raise ValidationError(f"Строка {source_row}: ожидается ровно 8 столбцов")
            cells += [""] * (8 - len(cells))
            block_no, well_no = cells[0], cells[1]
            if not block_no or not well_no:
                raise ValidationError(
                    f"Строка {source_row}: блок и скважина должны быть заполнены"
                )

            def number(value: str, column_name: str) -> float | None:
                value = value.replace("\u00a0", "").replace(" ", "").replace(",", ".")
                if not value:
                    return None
                try:
                    result = float(value)
                except ValueError as error:
                    raise ValidationError(
                        f"Строка {source_row}: «{column_name}» должно быть числом"
                    ) from error
                if not math.isfinite(result):
                    raise ValidationError(
                        f"Строка {source_row}: «{column_name}» должно быть конечным числом"
                    )
                return result

            item = {
                "source_row": source_row,
                "block_no": block_no,
                "well_no": well_no,
                "coord_y": number(cells[2], "Y"),
                "coord_x": number(cells[3], "X"),
                "coord_z": number(cells[4], "Z"),
                "depth_m": number(cells[5], "глубина"),
                "filter_from_m": number(cells[6], "верх фильтра"),
                "filter_to_m": number(cells[7], "низ фильтра"),
            }
            for key in ("depth_m", "filter_from_m", "filter_to_m"):
                if item[key] is not None and item[key] < 0:
                    label = dict(StructureService.BULK_WELL_FIELDS)[key]
                    raise ValidationError(
                        f"Строка {source_row}: «{label}» не может быть отрицательным"
                    )
            rows.append(item)
        if not rows:
            raise ValidationError("В таблице нет строк для обработки")
        return rows

    def preview_bulk_wells(self, rows: list[dict]) -> list[dict]:
        with self.db.connect() as con:
            return self._build_bulk_well_plan(con, rows)

    def _build_bulk_well_plan(self, con, rows: list[dict]) -> list[dict]:
        blocks = {
            row["block_no"].strip().casefold(): {
                "id": row["id"], "block_no": row["block_no"], "new": False
            }
            for row in con.execute("SELECT id,block_no FROM blocks")
        }
        wells = {}
        for row in con.execute(
            """SELECT w.id,w.well_no,w.block_id,b.block_no,
                      w.coord_x,w.coord_y,w.coord_z,w.depth_m,
                      w.filter_from_m,w.filter_to_m
               FROM wells w JOIN blocks b ON b.id=w.block_id"""
        ):
            wells[(row["block_no"].strip().casefold(), row["well_no"].strip().casefold())] = {
                **row, "new": False
            }

        plan: list[dict] = []
        for source in rows:
            block_key = source["block_no"].strip().casefold()
            well_key = (block_key, source["well_no"].strip().casefold())
            block = blocks.get(block_key)
            create_block = block is None
            if create_block:
                block = {"id": None, "block_no": source["block_no"].strip(), "new": True}
                blocks[block_key] = block

            well = wells.get(well_key)
            create_well = well is None
            updates = {}
            if create_well:
                mode = "PR" if source["well_no"].strip().startswith("0") else "VR"
                well = {
                    "id": None,
                    "well_no": source["well_no"].strip(),
                    "block_id": block["id"],
                    "block_no": block["block_no"],
                    "new": True,
                    **{key: source[key] for key, _label in self.BULK_WELL_FIELDS},
                }
                wells[well_key] = well
                updates = {
                    key: source[key]
                    for key, _label in self.BULK_WELL_FIELDS
                    if source[key] is not None
                }
            else:
                mode = None
                for key, _label in self.BULK_WELL_FIELDS:
                    if well.get(key) is None and source[key] is not None:
                        updates[key] = source[key]
                        well[key] = source[key]

            effective_top = well.get("filter_from_m")
            effective_bottom = well.get("filter_to_m")
            if (
                effective_top is not None and effective_bottom is not None
                and effective_top > effective_bottom
            ):
                raise ValidationError(
                    f"Строка {source['source_row']}: верх фильтра не может быть ниже низа"
                )

            labels = [label for key, label in self.BULK_WELL_FIELDS if key in updates]
            messages = []
            if create_block:
                messages.append("будет создан блок")
            if create_well:
                messages.append(f"будет добавлена скважина {mode}")
                if labels:
                    messages.append("данные: " + ", ".join(labels))
            elif labels:
                messages.append("будут дополнены: " + ", ".join(labels))
            if not messages:
                messages.append("без изменений")
            plan.append({
                "source": source,
                "block_key": block_key,
                "well_key": well_key,
                "create_block": create_block,
                "create_well": create_well,
                "mode": mode,
                "updates": updates,
                "message": "; ".join(messages),
            })
        return plan

    @staticmethod
    def _create_default_collectors(con, block_id: int, count: int = 2) -> None:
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
                    """INSERT INTO vr_pipelines(block_id,pipeline_no,name,is_active)
                       VALUES (?,?,?,1)""",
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
                    """INSERT INTO acid_pipelines(
                           block_id,pipeline_no,vr_pipeline_id,name,is_active
                       ) VALUES (?,?,?,?,1)""",
                    (block_id, number, vr_id, f"К-{number}"),
                )
        con.execute(
            """UPDATE blocks
               SET vr_pipelines_count=MAX(COALESCE(vr_pipelines_count,0),?),
                   acid_pipelines_count=MAX(COALESCE(acid_pipelines_count,0),?)
               WHERE id=?""",
            (count, count, block_id),
        )

    def apply_bulk_wells(self, rows: list[dict]) -> dict:
        with self.db.connect() as con:
            plan = self._build_bulk_well_plan(con, rows)
            block_ids = {
                row["block_no"].strip().casefold(): row["id"]
                for row in con.execute("SELECT id,block_no FROM blocks")
            }
            well_ids = {
                (row["block_no"].strip().casefold(), row["well_no"].strip().casefold()): row["id"]
                for row in con.execute(
                    """SELECT w.id,w.well_no,b.block_no
                       FROM wells w JOIN blocks b ON b.id=w.block_id"""
                )
            }
            result = {"blocks": 0, "wells": 0, "fields": 0, "unchanged": 0}
            for item in plan:
                source = item["source"]
                if item["create_block"]:
                    block_id = int(con.execute(
                        """INSERT INTO blocks(
                               block_no,vr_pipelines_count,acid_pipelines_count,
                               status,dashboard_order
                           ) VALUES (?,?,?,'active',
                               (SELECT COALESCE(MAX(dashboard_order),0)+1 FROM blocks))""",
                        (source["block_no"].strip(), 2, 2),
                    ).lastrowid)
                    self._create_default_collectors(con, block_id)
                    block_ids[item["block_key"]] = block_id
                    result["blocks"] += 1
                block_id = block_ids[item["block_key"]]

                if item["create_well"]:
                    values = item["updates"]
                    well_id = int(con.execute(
                        """INSERT INTO wells(
                               block_id,well_no,type,current_mode,coord_x,coord_y,
                               coord_z,depth_m,filter_from_m,filter_to_m,status
                           ) VALUES (?,?,?,?,?,?,?,?,?,?,'active')""",
                        (
                            block_id, source["well_no"].strip(), item["mode"], item["mode"],
                            values.get("coord_x"), values.get("coord_y"),
                            values.get("coord_z"), values.get("depth_m"),
                            values.get("filter_from_m"), values.get("filter_to_m"),
                        ),
                    ).lastrowid)
                    vr_pipeline_id = None
                    if item["mode"] == "VR":
                        pipeline = con.execute(
                            """SELECT id FROM vr_pipelines
                               WHERE block_id=? AND is_active=1 ORDER BY pipeline_no LIMIT 1""",
                            (block_id,),
                        ).fetchone()
                        if pipeline is None:
                            self._create_default_collectors(con, block_id)
                            pipeline = con.execute(
                                """SELECT id FROM vr_pipelines
                                   WHERE block_id=? AND is_active=1 ORDER BY pipeline_no LIMIT 1""",
                                (block_id,),
                            ).fetchone()
                        vr_pipeline_id = pipeline["id"]
                    con.execute(
                        """INSERT INTO well_pipeline_connections(
                               well_id,vr_pipeline_id,connection_date,mode
                           ) VALUES (?,?,?,?)""",
                        (well_id, vr_pipeline_id, date.today().isoformat(), item["mode"]),
                    )
                    well_ids[item["well_key"]] = well_id
                    result["wells"] += 1
                    result["fields"] += len(values)
                elif item["updates"]:
                    assignments = ",".join(f"{key}=?" for key in item["updates"])
                    con.execute(
                        f"UPDATE wells SET {assignments} WHERE id=?",
                        (*item["updates"].values(), well_ids[item["well_key"]]),
                    )
                    result["fields"] += len(item["updates"])
                else:
                    result["unchanged"] += 1
            return result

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
