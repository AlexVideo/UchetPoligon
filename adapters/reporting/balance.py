from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.models.balance import BalanceScenarioResult


_NAVY = "16324F"
_BLUE = "1F4E78"
_LIGHT_BLUE = "D9EAF7"
_GREEN = "DDEBF7"
_RED = "F4CCCC"
_AMBER = "FFF2CC"
_WHITE = "FFFFFF"
_GRAY = "E7E6E6"
_THIN = Side(style="thin", color="C9D3DD")


class BalanceScenarioExporter:
    def export(
        self,
        path: str | Path,
        source_date: str,
        result: BalanceScenarioResult,
        radius_m: float,
        balance_coefficient: float,
        uniform_debit_m3h: float,
    ) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        workbook.remove(workbook.active)
        self._summary(
            workbook, source_date, result, radius_m,
            balance_coefficient, uniform_debit_m3h,
        )
        self._pumps(workbook, result)
        self._injectors(workbook, result)
        self._links(workbook, result)
        workbook.save(target)
        return target

    @staticmethod
    def _title(sheet, text: str, last_column: int) -> None:
        sheet.merge_cells(
            start_row=1, start_column=1, end_row=1, end_column=last_column
        )
        cell = sheet.cell(1, 1, text)
        cell.font = Font(name="Segoe UI", size=16, bold=True, color=_WHITE)
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.alignment = Alignment(horizontal="left", vertical="center")
        sheet.row_dimensions[1].height = 30
        sheet.sheet_view.showGridLines = False

    @staticmethod
    def _header(sheet, row: int, headers: list[str]) -> None:
        for column, header in enumerate(headers, 1):
            cell = sheet.cell(row, column, header)
            cell.font = Font(name="Segoe UI", bold=True, color=_WHITE)
            cell.fill = PatternFill("solid", fgColor=_BLUE)
            cell.alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )
            cell.border = Border(bottom=_THIN)
        sheet.row_dimensions[row].height = 30

    @staticmethod
    def _finish_table(
        sheet, first_row: int, last_row: int, widths: list[float]
    ) -> None:
        if last_row >= first_row:
            sheet.auto_filter.ref = (
                f"A{first_row}:{get_column_letter(len(widths))}{last_row}"
            )
        sheet.freeze_panes = f"A{first_row + 1}"
        for column, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(column)].width = width
        for row in sheet.iter_rows(
            min_row=first_row + 1, max_row=max(first_row + 1, last_row)
        ):
            for cell in row:
                cell.font = Font(name="Segoe UI", size=10)
                cell.alignment = Alignment(vertical="center")
                cell.border = Border(bottom=_THIN)

    def _summary(
        self,
        workbook,
        source_date: str,
        result: BalanceScenarioResult,
        radius_m: float,
        balance_coefficient: float,
        uniform_debit_m3h: float,
    ) -> None:
        sheet = workbook.create_sheet("Сводка")
        self._title(sheet, "Баланс добычного полигона", 4)
        source = date.fromisoformat(source_date)
        rows = [
            ("Сценарий", result.title),
            (
                "Статус",
                (
                    "Точный баланс — 100 %"
                    if result.status == "ok"
                    else (
                        "Допустимый баланс"
                        if result.status == "acceptable"
                        else "Баланс невозможен"
                    )
                ),
            ),
            ("Пояснение", result.message),
            ("Последние закрытые сутки", source),
            ("Радиус влияния, м", float(radius_m)),
            ("Коэффициент закачка/откачка", float(balance_coefficient)),
        ]
        if result.direction == "uniform":
            rows.append(("Единый дебит ПР, м³/ч", float(uniform_debit_m3h)))
        for row_index, (label, value) in enumerate(rows, 3):
            sheet.cell(row_index, 1, label)
            sheet.cell(row_index, 2, value)
            sheet.merge_cells(
                start_row=row_index, start_column=2,
                end_row=row_index, end_column=4,
            )
            sheet.cell(row_index, 1).font = Font(name="Segoe UI", bold=True)
            sheet.cell(row_index, 1).fill = PatternFill("solid", fgColor=_LIGHT_BLUE)
            sheet.cell(row_index, 2).font = Font(name="Segoe UI")
            sheet.cell(row_index, 2).alignment = Alignment(wrap_text=True)
        date_row = 6
        sheet.cell(date_row, 2).number_format = "yyyy-mm-dd"

        summary_row = 12
        self._header(
            sheet, summary_row,
            ["Показатель", "Значение", "Единица", "Контроль"],
        )
        metrics = [
            ("Суммарная откачка", result.total_pump_m3h, "м³/ч", ""),
            (
                "Требуется закачки",
                result.total_required_injection_m3h,
                "м³/ч",
                "",
            ),
            ("Назначено закачки", result.total_injection_m3h, "м³/ч", ""),
            ("Дефицит", result.deficit_m3h, "м³/ч", ""),
            (
                "Неиспользованная закачка",
                result.unused_injection_m3h,
                "м³/ч",
                "",
            ),
            (
                "Обеспеченность ПР",
                (
                    min(
                        (row["coverage_percent"] for row in result.pumps),
                        default=0.0,
                    ) / 100.0
                ),
                "%",
                (
                    "100 %"
                    if result.status == "ok"
                    else (
                        "Допустимо"
                        if result.status == "acceptable"
                        else "Не выполнено"
                    )
                ),
            ),
        ]
        for row_index, metric in enumerate(metrics, summary_row + 1):
            for column, value in enumerate(metric, 1):
                sheet.cell(row_index, column, value)
            sheet.cell(row_index, 2).number_format = (
                "0.0%" if metric[2] == "%" else "0.0"
            )
        warnings_row = summary_row + len(metrics) + 2
        sheet.cell(warnings_row, 1, "Предупреждения")
        sheet.cell(warnings_row, 1).font = Font(bold=True)
        sheet.cell(warnings_row, 1).fill = PatternFill("solid", fgColor=_AMBER)
        warning_text = "\n".join(result.warnings) or "Нет"
        sheet.merge_cells(
            start_row=warnings_row, start_column=2,
            end_row=warnings_row + 2, end_column=4,
        )
        sheet.cell(warnings_row, 2, warning_text)
        sheet.cell(warnings_row, 2).alignment = Alignment(
            wrap_text=True, vertical="top"
        )
        sheet.column_dimensions["A"].width = 32
        sheet.column_dimensions["B"].width = 24
        sheet.column_dimensions["C"].width = 18
        sheet.column_dimensions["D"].width = 22
        sheet.freeze_panes = "A13"
        status_fill = (
            _GREEN if result.status == "ok"
            else _AMBER if result.status == "acceptable"
            else _RED
        )
        sheet.cell(4, 2).fill = PatternFill("solid", fgColor=status_fill)

    def _pumps(self, workbook, result: BalanceScenarioResult) -> None:
        sheet = workbook.create_sheet("Откачные")
        self._title(sheet, f"Откачные — {result.title}", 10)
        headers = [
            "Блок", "ПР", "Факт, м³/ч", "Текущий максимум, м³/ч",
            "Расчётный дебит, м³/ч", "Требуется раствора, м³/ч",
            "Поступает, м³/ч", "Обеспеченность", "Дефицит, м³/ч",
            "Состояние",
        ]
        self._header(sheet, 3, headers)
        for row_index, row in enumerate(result.pumps, 4):
            values = [
                row["block_no"], row["well_no"], row["fact_m3h"],
                row["max_current_m3h"], row["debit_m3h"],
                row["required_injection_m3h"], row["supplied_m3h"],
                row["coverage_percent"] / 100.0, row["deficit_m3h"],
                (
                    "Достигнут текущий максимум"
                    if row["at_limit"]
                    else (
                        "Ограничение задано"
                        if row["max_current_m3h"] is not None
                        else "Без ограничения"
                    )
                ),
            ]
            for column, value in enumerate(values, 1):
                sheet.cell(row_index, column, value)
            for column in (3, 4, 5, 6, 7, 9):
                sheet.cell(row_index, column).number_format = "0.0"
            sheet.cell(row_index, 8).number_format = "0.0%"
            if row["coverage_percent"] != 100.0:
                sheet.cell(row_index, 8).fill = PatternFill("solid", fgColor=_RED)
            if row["at_limit"]:
                sheet.cell(row_index, 10).fill = PatternFill("solid", fgColor=_AMBER)
        self._finish_table(
            sheet, 3, 3 + len(result.pumps),
            [16, 16, 14, 22, 20, 24, 18, 18, 16, 28],
        )
        for row_index in range(4, 4 + len(result.pumps)):
            for column in (1, 2):
                sheet.cell(row_index, column).alignment = Alignment(
                    horizontal="left", vertical="center"
                )

    def _injectors(self, workbook, result: BalanceScenarioResult) -> None:
        sheet = workbook.create_sheet("Закачные")
        self._title(sheet, f"Закачные — {result.title}", 7)
        headers = [
            "Блок", "ВР", "Факт, м³/ч", "Действующий регламент, м³/ч",
            "Текущий максимум, м³/ч", "Расчёт, м³/ч", "Состояние",
        ]
        self._header(sheet, 3, headers)
        for row_index, row in enumerate(result.injectors, 4):
            values = [
                row["block_no"], row["well_no"], row["fact_m3h"],
                row["regulation_m3h"], row["max_current_m3h"],
                row["calculated_m3h"],
                (
                    "Достигнут текущий максимум"
                    if row["at_limit"]
                    else (
                        "Ограничение задано"
                        if row["max_current_m3h"] is not None
                        else "Без ограничения"
                    )
                ),
            ]
            for column, value in enumerate(values, 1):
                sheet.cell(row_index, column, value)
            for column in (3, 4, 5, 6):
                sheet.cell(row_index, column).number_format = "0.0"
            if row["at_limit"]:
                sheet.cell(row_index, 7).fill = PatternFill("solid", fgColor=_AMBER)
        self._finish_table(
            sheet, 3, 3 + len(result.injectors),
            [16, 16, 14, 26, 23, 16, 28],
        )
        for row_index in range(4, 4 + len(result.injectors)):
            for column in (1, 2):
                sheet.cell(row_index, column).alignment = Alignment(
                    horizontal="left", vertical="center"
                )

    def _links(self, workbook, result: BalanceScenarioResult) -> None:
        sheet = workbook.create_sheet("Распределение")
        self._title(sheet, f"Распределение раствора — {result.title}", 7)
        headers = [
            "Закачная", "Блок ВР", "Откачная", "Блок ПР",
            "Расстояние, м", "Коэффициент влияния", "Поступление, м³/ч",
        ]
        self._header(sheet, 3, headers)
        pumps = {row["id"]: row for row in result.pumps}
        injectors = {row["id"]: row for row in result.injectors}
        rows = sorted(
            result.links,
            key=lambda row: (
                injectors.get(row["injector_id"], {}).get("well_no", ""),
                -row["flow_m3h"],
            ),
        )
        for row_index, row in enumerate(rows, 4):
            injector = injectors.get(row["injector_id"], {})
            pump = pumps.get(row["pump_id"], {})
            values = [
                injector.get("well_no", row["injector_id"]),
                injector.get("block_no", ""),
                pump.get("well_no", row["pump_id"]),
                pump.get("block_no", ""),
                row["distance_m"],
                row["weight"],
                row["flow_m3h"],
            ]
            for column, value in enumerate(values, 1):
                sheet.cell(row_index, column, value)
            sheet.cell(row_index, 5).number_format = "0.0"
            sheet.cell(row_index, 6).number_format = "0.000000"
            sheet.cell(row_index, 7).number_format = "0.0"
        self._finish_table(
            sheet, 3, 3 + len(rows),
            [18, 16, 18, 16, 18, 22, 22],
        )
        for row_index in range(4, 4 + len(rows)):
            for column in (1, 2, 3, 4):
                sheet.cell(row_index, column).alignment = Alignment(
                    horizontal="left", vertical="center"
                )
