from __future__ import annotations

import re

from core.db.dao import Database, ValidationError


def natural_well_key(name: str) -> tuple:
    """Числовой порядок без изменения отображаемого имени скважины."""
    text = str(name or "")
    digits = "".join(re.findall(r"\d", text)).lstrip("0")
    return (0, int(digits or "0"), text.casefold()) if re.search(r"\d", text) else (1, 0, text.casefold())


class WellOrderService:
    CONTEXT_LABELS = {
        "input_vr": "Ввод данных — ВР",
        "input_pr": "Ввод данных — ПР",
        "regulations_vr": "Регламенты — ВР",
        "regulations_pr": "Регламенты — ПР",
        "analyses": "Анализы ПР",
        "overview_pr": "Обзор блока — ПР",
        "overview_vr": "Обзор блока — ВР",
        "dropdowns_pr": "Выпадающие списки и справочники — ПР",
        "dropdowns_vr": "Выпадающие списки и справочники — ВР",
    }

    def __init__(self, db: Database):
        self.db = db

    def sort_rows(self, rows: list[dict], context: str, block_id: int) -> list[dict]:
        with self.db.connect() as con:
            ranks = {
                int(row["well_id"]): int(row["sort_order"])
                for row in con.execute(
                    "SELECT well_id,sort_order FROM well_sort_preferences WHERE context=? AND block_id=?",
                    (context, block_id),
                )
            }
        return sorted(
            rows,
            key=lambda row: (
                0, ranks[int(row.get("id", row.get("well_id")))]
            ) if int(row.get("id", row.get("well_id"))) in ranks else (
                1, *natural_well_key(row["well_no"]), int(row.get("id", row.get("well_id")))
            ),
        )

    def sort_mixed_rows(self, rows: list[dict], block_id: int) -> list[dict]:
        """ПР всегда располагаются перед ВР; порядок внутри типов независим."""
        mode = lambda row: row.get("mode") or row.get("well_type") or row.get("type")
        pr = [row for row in rows if mode(row) == "PR"]
        vr = [row for row in rows if mode(row) == "VR"]
        other = [row for row in rows if row not in pr and row not in vr]
        return [
            *self.sort_rows(pr, "dropdowns_pr", block_id),
            *self.sort_rows(vr, "dropdowns_vr", block_id),
            *sorted(other, key=lambda row: natural_well_key(row["well_no"])),
        ]

    def list_wells(self, block_id: int, context: str, well_type: str | None = None) -> list[dict]:
        params: list = [block_id]
        type_clause = ""
        if well_type:
            type_clause = "AND COALESCE(NULLIF(current_mode,''),type)=?"
            params.append(well_type)
        with self.db.connect() as con:
            rows = list(con.execute(
                f"""SELECT id,well_no,COALESCE(NULLIF(current_mode,''),type) AS mode
                    FROM wells WHERE block_id=? AND status='active' {type_clause}""",
                params,
            ))
        return self.sort_rows(rows, context, block_id)

    def save(self, context: str, block_id: int, well_ids: list[int]) -> None:
        if context not in self.CONTEXT_LABELS:
            raise ValidationError("Неизвестный профиль сортировки")
        if len(well_ids) != len(set(well_ids)):
            raise ValidationError("Скважина указана в порядке дважды")
        with self.db.connect() as con:
            valid = {row["id"] for row in con.execute(
                "SELECT id FROM wells WHERE block_id=? AND status='active'", (block_id,)
            )}
            if not set(well_ids).issubset(valid):
                raise ValidationError("В списке есть скважина другого блока")
            con.execute(
                "DELETE FROM well_sort_preferences WHERE context=? AND block_id=?",
                (context, block_id),
            )
            con.executemany(
                "INSERT INTO well_sort_preferences(context,block_id,well_id,sort_order) VALUES (?,?,?,?)",
                [(context, block_id, well_id, index) for index, well_id in enumerate(well_ids)],
            )

    def reset(self, context: str, block_id: int) -> None:
        with self.db.connect() as con:
            con.execute(
                "DELETE FROM well_sort_preferences WHERE context=? AND block_id=?",
                (context, block_id),
            )
