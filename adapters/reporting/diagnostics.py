from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.models.diagnostics import DiagnosticResult


class DiagnosticExporter:
    """Экспорт расчётной диагностики без сохранения результата в базе."""

    def export(self, path: str | Path, result: DiagnosticResult) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        workbook.remove(workbook.active)
        self._summary(workbook, result)
        self._recommendations(workbook, result)
        workbook.save(target)
        return target

    @staticmethod
    def _title(sheet, text: str, columns: int) -> None:
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=columns)
        cell = sheet.cell(1, 1, text)
        cell.font = Font(name="Segoe UI", size=16, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="16324F")
        cell.alignment = Alignment(vertical="center")
        sheet.row_dimensions[1].height = 30
        sheet.sheet_view.showGridLines = False

    @staticmethod
    def _table(sheet, headers: list[str], rows: list[list], widths: list[int]) -> None:
        header_row = 3
        for column, header in enumerate(headers, 1):
            cell = sheet.cell(header_row, column, header)
            cell.font = Font(name="Segoe UI", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row_index, values in enumerate(rows, header_row + 1):
            for column, value in enumerate(values, 1):
                cell = sheet.cell(row_index, column, value)
                cell.font = Font(name="Segoe UI", size=10)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.freeze_panes = "A4"
        if rows:
            sheet.auto_filter.ref = f"A3:{get_column_letter(len(headers))}{3 + len(rows)}"
        for column, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(column)].width = width

    def _summary(self, workbook, result: DiagnosticResult) -> None:
        sheet = workbook.create_sheet("Сводка")
        self._title(sheet, "Диагностика и рекомендации РВР", 4)
        values = [
            ("Последние закрытые сутки", result.date),
            ("Сценарий", result.scenario_title),
            ("Источник целевого дебита", result.target_basis),
            ("Радиус влияния, м", result.radius_m),
            ("Коэффициент закачка/откачка", result.balance_coefficient),
            ("Период оценки, ч", result.hours),
            ("Недополученный дебит, м³/ч", result.total_lost_debit_m3h),
            ("Потери металла, кг/сут", result.total_lost_metal_kg_day),
            (
                "Полнота оценки металла",
                "Полная" if result.metal_estimate_complete else "Неполная: отсутствуют анализы",
            ),
        ]
        for row_index, (label, value) in enumerate(values, 3):
            sheet.cell(row_index, 1, label).font = Font(name="Segoe UI", bold=True)
            sheet.cell(row_index, 2, value)
            sheet.merge_cells(start_row=row_index, start_column=2, end_row=row_index, end_column=4)
        warning_row = 3 + len(values) + 2
        sheet.cell(warning_row, 1, "Предупреждения").font = Font(name="Segoe UI", bold=True)
        sheet.merge_cells(start_row=warning_row, start_column=2, end_row=warning_row, end_column=4)
        sheet.cell(warning_row, 2, "\n".join(dict.fromkeys(result.warnings)) or "Нет")
        sheet.cell(warning_row, 2).alignment = Alignment(wrap_text=True, vertical="top")
        sheet.column_dimensions["A"].width = 34
        sheet.column_dimensions["B"].width = 30
        sheet.column_dimensions["C"].width = 20
        sheet.column_dimensions["D"].width = 20

    def _recommendations(self, workbook, result: DiagnosticResult) -> None:
        sheet = workbook.create_sheet("Рекомендации РВР")
        self._title(sheet, "Скважины, на которых требуется РВР", 6)
        headers = [
            "Скважина, где делать РВР",
            "Текущее значение, м³/ч",
            "Целевое значение, м³/ч",
            "На что влияет",
            "Прирост металла, кг/сут",
            "Причина",
        ]
        rows = []
        pumps_by_identity = {
            (row["block_no"], row["well_no"]): row for row in result.pumps
        }
        planned_vr_recovery: dict[tuple[str, str], float] = {}
        for recommendation in result.recommendations:
            if recommendation["kind"] != "VR":
                continue
            for item in recommendation["affected_pumps"]:
                identity = (item["block_no"], item["well_no"])
                planned_vr_recovery[identity] = round(
                    planned_vr_recovery.get(identity, 0.0)
                    + item["recoverable_debit_m3h"],
                    1,
                )
        for row in result.recommendations:
            affected = "\n".join(
                f"ПР {item['block_no']} / {item['well_no']}: "
                f"+{item['recoverable_debit_m3h']:.1f} м³/ч"
                for item in row["affected_pumps"]
            )
            if row["kind"] == "VR":
                well_label = f"ВР {row['block_no']} / {row['well_no']}"
                reasons = []
                for item in row["affected_pumps"]:
                    pump = pumps_by_identity.get(
                        (item["block_no"], item["well_no"])
                    )
                    if pump is None:
                        reasons.append(
                            f"ПР {item['block_no']} / {item['well_no']} "
                            "недостаточно обеспечена раствором"
                        )
                    else:
                        identity = (item["block_no"], item["well_no"])
                        remaining = round(max(
                            pump["injector_gap_m3h"]
                            - planned_vr_recovery.get(identity, 0.0),
                            0.0,
                        ), 1)
                        tail = (
                            f"; после всех рекомендованных РВР останется "
                            f"дефицит {remaining:.1f} м³/ч"
                            if remaining > 0.2 else
                            "; совокупные рекомендации закрывают дефицит"
                        )
                        reasons.append(
                            f"ПР {item['block_no']} / {item['well_no']} "
                            f"не хватает {pump['injector_gap_m3h']:.1f} м³/ч. "
                            f"РВР этой ВР добавит "
                            f"{item['recoverable_debit_m3h']:.1f} м³/ч"
                            f"{tail}"
                        )
                reason = "\n".join(reasons)
            else:
                well_label = f"ПР {row['block_no']} / {row['well_no']}"
                pump = pumps_by_identity.get((row["block_no"], row["well_no"]))
                supported = (
                    pump["supported_debit_m3h"] if pump is not None
                    else row["target_m3h"]
                )
                reason = (
                    f"ПР обеспечена раствором для дебита {supported:.1f} м³/ч, "
                    f"но фактический дебит составляет только "
                    f"{row['current_m3h']:.1f} м³/ч. "
                    "Вероятно, ограничение самой откачной скважины"
                )
            rows.append([
                well_label, row["current_m3h"], row["target_m3h"],
                affected, row["recoverable_metal_kg_day"], reason,
            ])
        self._table(
            sheet, headers, rows,
            [28, 20, 20, 36, 24, 70],
        )
