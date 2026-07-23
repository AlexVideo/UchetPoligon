from __future__ import annotations
from typing import Dict, Any, List, Optional
from core.db.dao import Database

class ModeService:
    """Работа с режимами скважин и блоков."""
    def __init__(self, db: Database):
        self.db = db

    def get_well_mode_on_date(self, well_id: int, target_date: str) -> Optional[str]:
        """Режим скважины на дату; учитываем возможное время с помощью substr."""
        with self.db.connect() as con:
            row = con.execute("""
                SELECT mode
                FROM well_mode_history
                WHERE well_id=?
                  AND substr(date_from,1,10) <= ?
                  AND (date_to IS NULL OR substr(date_to,1,10) >= ?)
                ORDER BY substr(date_from,1,10) DESC, id DESC
                LIMIT 1
            """, (well_id, target_date, target_date)).fetchone()
            if row:
                return row["mode"]
            w = con.execute("SELECT type FROM wells WHERE id=?", (well_id,)).fetchone()
            return w["type"] if w else None

    def get_block_mode_on_date(self, block_id: int, target_date: str) -> Optional[str]:
        with self.db.connect() as con:
            row = con.execute("""
                SELECT mode
                FROM block_mode_history
                WHERE block_id=?
                  AND substr(date_from,1,10) <= ?
                  AND (date_to IS NULL OR substr(date_to,1,10) >= ?)
                ORDER BY substr(date_from,1,10) DESC, id DESC
                LIMIT 1
            """, (block_id, target_date, target_date)).fetchone()
            return row["mode"] if row else None

    def add_well_mode_interval(
        self, well_id: int, mode: str, date_from: str,
        date_to: Optional[str] = None, note: Optional[str] = None
    ) -> bool:
        try:
            with self.db.connect() as con:
                con.execute("""
                    INSERT INTO well_mode_history(well_id, mode, date_from, date_to, note)
                    VALUES(?,?,?,?,?)
                """, (well_id, mode, date_from, date_to, note))
            return True
        except Exception as e:
            print("Ошибка добавления режима скважины:", e)
            return False

    def add_block_mode_interval(
        self, block_id: int, mode: str, date_from: str,
        date_to: Optional[str] = None, note: Optional[str] = None
    ) -> bool:
        try:
            with self.db.connect() as con:
                con.execute("""
                    INSERT INTO block_mode_history(block_id, mode, date_from, date_to, note)
                    VALUES(?,?,?,?,?)
                """, (block_id, mode, date_from, date_to, note))
            return True
        except Exception as e:
            print("Ошибка добавления режима блока:", e)
            return False

    def get_well_mode_history(self, well_id: int) -> List[Dict[str, Any]]:
        with self.db.connect() as con:
            rows = list(con.execute("""
                SELECT id, mode, date_from, date_to, note
                FROM well_mode_history
                WHERE well_id=?
                ORDER BY date_from DESC, id DESC
            """, (well_id,)))
        return [dict(r) for r in rows]

    def get_block_mode_history(self, block_id: int) -> List[Dict[str, Any]]:
        with self.db.connect() as con:
            rows = list(con.execute("""
                SELECT id, mode, date_from, date_to, note
                FROM block_mode_history
                WHERE block_id=?
                ORDER BY date_from DESC, id DESC
            """, (block_id,)))
        return [dict(r) for r in rows]

    def update_well_mode_interval(self, interval_id: int, **updates) -> bool:
        if not updates:
            return False
        allowed = ("mode", "date_from", "date_to", "note")
        sets, params = [], []
        for k, v in updates.items():
            if k in allowed:
                sets.append(f"{k}=?")
                params.append(v)
        if not sets:
            return False
        params.append(interval_id)
        try:
            with self.db.connect() as con:
                con.execute(f"UPDATE well_mode_history SET {', '.join(sets)} WHERE id=?", params)
            return True
        except Exception as e:
            print("Ошибка обновления режима скважины:", e)
            return False

    def get_mode_statistics(self, start_date: str, end_date: str) -> Dict[str, Any]:
        with self.db.connect() as con:
            well_stats = list(con.execute("""
                SELECT h.mode, COUNT(DISTINCT h.well_id) AS wells_count, COUNT(*) AS intervals_count
                FROM well_mode_history h
                WHERE substr(h.date_from,1,10) <= ? AND (h.date_to IS NULL OR substr(h.date_to,1,10) >= ?)
                GROUP BY h.mode
            """, (end_date, start_date)))
            block_stats = list(con.execute("""
                SELECT h.mode, COUNT(DISTINCT h.block_id) AS blocks_count, COUNT(*) AS intervals_count
                FROM block_mode_history h
                WHERE substr(h.date_from,1,10) <= ? AND (h.date_to IS NULL OR substr(h.date_to,1,10) >= ?)
                GROUP BY h.mode
            """, (end_date, start_date)))
        return {
            "period": {"start": start_date, "end": end_date},
            "well_modes": [dict(r) for r in well_stats],
            "block_modes": [dict(r) for r in block_stats],
        } 