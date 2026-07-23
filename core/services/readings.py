from __future__ import annotations
from typing import Dict, Any, Optional
from core.db.dao import Database
from core.models.readings import DailyReading

def _nz(x, default=0.0) -> float:
    return float(x) if x is not None else float(default)

class ReadingsService:
    """Сервис для расчётов показаний скважин и блоков."""
    def __init__(self, db: Database):
        self.db = db

    def calculate_pr_volume(self, reading: DailyReading) -> float:
        """Объём PR за день по счётчику (м³)."""
        prev_eff = _nz(reading.pr_counter_prev_eff)
        curr = _nz(reading.pr_counter_curr)
        return curr - prev_eff if curr >= prev_eff else 0.0

    def calculate_pr_rate(self, reading: DailyReading) -> Optional[float]:
        """Дебит (м³/час) — объём / (часы - простои)."""
        volume = self.calculate_pr_volume(reading)
        hours = _nz(reading.pr_hours) - _nz(reading.pr_downtime_h)
        if hours <= 0:
            return None
        return round(volume / hours, 3)

    def calculate_injectivity(self, reading: DailyReading) -> Optional[float]:
        """Инжективность VR (м³/час) — VR объём / (часы - простои)."""
        if _nz(reading.vr_volume_m3) <= 0:
            return None
        hours = _nz(reading.vr_hours) - _nz(reading.vr_downtime_h)
        if hours <= 0:
            return None
        return round(_nz(reading.vr_volume_m3) / hours, 3)

    def calculate_block_summary(self, date: str, block_id: int) -> Dict[str, Any]:
        """Сводка по блоку за день."""
        with self.db.connect() as con:
            rows = list(con.execute(
                "SELECT * FROM daily_readings WHERE date=? AND block_id=?",
                (date, block_id)
            ))

        if not rows:
            return {
                "date": date, "block_id": block_id, "wells_count": 0,
                "pr_m3": 0.0, "pr_hours": 0.0, "pr_rate_m3ph": 0.0,
                "vr_m3": 0.0, "vr_hours": 0.0, "injectivity_m3ph": 0.0,
                "pr_downtime_h": 0.0, "vr_downtime_h": 0.0,
            }

        total_pr_m3 = total_pr_hours = total_vr_m3 = total_vr_hours = 0.0
        total_pr_down = total_vr_down = 0.0

        for r in rows:
            # Убираем поля, которые не входят в DailyReading
            reading_data = {k: v for k, v in r.items() 
                           if k in DailyReading.__annotations__}
            reading = DailyReading(**reading_data)

            pr_vol = self.calculate_pr_volume(reading)
            total_pr_m3 += pr_vol
            total_pr_hours += _nz(reading.pr_hours)
            total_pr_down += _nz(reading.pr_downtime_h)

            total_vr_m3 += _nz(reading.vr_volume_m3)
            total_vr_hours += _nz(reading.vr_hours)
            total_vr_down += _nz(reading.vr_downtime_h)

        pr_rate = round(total_pr_m3 / total_pr_hours, 3) if total_pr_hours > 0 else 0.0
        inject = round(total_vr_m3 / total_vr_hours, 3) if total_vr_hours > 0 else 0.0

        return {
            "date": date,
            "block_id": block_id,
            "wells_count": len(rows),
            "pr_m3": round(total_pr_m3, 3),
            "pr_hours": round(total_pr_hours, 2),
            "pr_rate_m3ph": pr_rate,
            "vr_m3": round(total_vr_m3, 3),
            "vr_hours": round(total_vr_hours, 2),
            "injectivity_m3ph": inject,
            "pr_downtime_h": round(total_pr_down, 2),
            "vr_downtime_h": round(total_vr_down, 2),
        }

    def validate_reading(self, reading: DailyReading) -> Dict[str, Any]:
        """Валидация суточных показаний."""
        errors: list[str] = []
        warnings: list[str] = []

        prev_eff = _nz(reading.pr_counter_prev_eff)
        curr = _nz(reading.pr_counter_curr)

        if curr < prev_eff:
            errors.append("Счётчик PR уменьшился — возможен сброс/ошибка")

        pr_hours = _nz(reading.pr_hours)
        vr_hours = _nz(reading.vr_hours)
        pr_down = _nz(reading.pr_downtime_h)
        vr_down = _nz(reading.vr_downtime_h)

        if pr_hours > 24: errors.append("Часы работы PR превышают 24")
        if pr_hours < 0:  errors.append("Отрицательные часы работы PR")
        if vr_hours > 24: errors.append("Часы работы VR превышают 24")
        if vr_hours < 0:  errors.append("Отрицательные часы работы VR")

        if pr_down > pr_hours: errors.append("Простой PR превышает часы работы")
        if vr_down > vr_hours: errors.append("Простой VR превышает часы работы")

        if pr_hours == 0 and self.calculate_pr_volume(reading) > 0:
            warnings.append("Объём PR > 0 при нулевых часах работы")

        if vr_hours == 0 and _nz(reading.vr_volume_m3) > 0:
            warnings.append("Объём VR > 0 при нулевых часах работы")

        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "severity": "error" if errors else "warning" if warnings else "ok",
        } 