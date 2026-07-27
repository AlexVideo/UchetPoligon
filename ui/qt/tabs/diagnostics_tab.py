from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from adapters.reporting.diagnostics import DiagnosticExporter
from core.services.balance import INFLUENCE_MODELS
from core.services.diagnostics import DiagnosticService, TARGET_BASES


class DiagnosticsTab(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.service = DiagnosticService(db)
        self.exporter = DiagnosticExporter()
        self.result = None
        self._build_ui()
        self.reload()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        title = QLabel("Диагностика обеспеченности ПР и приоритет РВР")
        title.setStyleSheet("font-size:20px;font-weight:700;")
        root.addWidget(title)

        controls = QGroupBox("Параметры расчёта")
        row = QHBoxLayout(controls)
        self.date_label = QLabel("Последние закрытые сутки: —")
        self.date_label.setMinimumWidth(220)
        row.addWidget(self.date_label)

        scenario_form = QFormLayout()
        self.scenario = QComboBox()
        self.scenario.setMinimumWidth(290)
        for direction, prefix in (
            ("forward", "Закачные по фактическим дебитам ПР"),
            ("reverse", "Дебиты ПР по фактической закачке"),
            ("uniform", "Единый дебит ПР"),
        ):
            for model, title_text in INFLUENCE_MODELS.items():
                self.scenario.addItem(f"{prefix} — {title_text}", f"{direction}_{model}")
        self.scenario.currentIndexChanged.connect(self._scenario_changed)
        scenario_form.addRow("Сценарий", self.scenario)
        self.target_basis = QComboBox()
        for key, title_text in TARGET_BASES.items():
            self.target_basis.addItem(title_text, key)
        scenario_form.addRow("Целевой дебит ПР", self.target_basis)
        row.addLayout(scenario_form)

        parameters = QFormLayout()
        self.radius = self._spin(0.1, 100000.0, 90.0, 1, " м")
        self.coefficient = self._spin(0.1, 10.0, 1.00, 2)
        self.uniform_debit = self._spin(0.0, 10000.0, 7.0, 1, " м³/ч")
        self.hours = self._spin(0.1, 24.0, 24.0, 1, " ч")
        parameters.addRow("Радиус влияния", self.radius)
        parameters.addRow("Закачка / откачка", self.coefficient)
        parameters.addRow("Единый дебит ПР", self.uniform_debit)
        parameters.addRow("Период оценки", self.hours)
        row.addLayout(parameters)
        row.addStretch()

        self.calculate_button = QPushButton("Рассчитать диагностику")
        self.calculate_button.setStyleSheet("font-weight:700;padding:8px 16px;")
        self.calculate_button.clicked.connect(self.calculate)
        row.addWidget(self.calculate_button)
        self.export_button = QPushButton("Экспорт в Excel")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_excel)
        row.addWidget(self.export_button)
        root.addWidget(controls)

        self.summary = QLabel(
            "Результат не сохраняется в базе. Анализ блока используется только "
            "при отсутствии анализа конкретной ПР и всегда отмечается предупреждением."
        )
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet("color:#F6C85F;")
        root.addWidget(self.warning)

        self.rvr_table = self._table([
            "Скважина, где делать РВР",
            "Текущее значение, м³/ч",
            "Целевое значение, м³/ч",
            "На что влияет",
            "Прирост металла, кг/сут",
            "Причина",
        ])
        self.rvr_table.horizontalHeader().setSectionResizeMode(
            5, QHeaderView.ResizeMode.Stretch
        )
        root.addWidget(self._rvr_page(), 1)
        self._scenario_changed()

    @staticmethod
    def _spin(minimum, maximum, value, decimals, suffix=""):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(value)
        spin.setSuffix(suffix)
        return spin

    @staticmethod
    def _table(headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setDefaultSectionSize(145)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    def _rvr_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Здесь показаны только скважины, на которых требуется РВР. "
            "Целевое значение — безопасный режим после РВР: назначенный объём "
            "будет полностью отобран указанными ПР."
        )
        note.setWordWrap(True)
        note.setStyleSheet(
            "background:#17324D;color:#D9EAF7;border:1px solid #315A78;"
            "border-radius:4px;padding:8px;"
        )
        layout.addWidget(note)
        layout.addWidget(self.rvr_table)
        return page

    def _scenario_changed(self) -> None:
        self.uniform_debit.setEnabled(str(self.scenario.currentData()).startswith("uniform_"))

    def reload(self) -> None:
        try:
            data = self.service.balance.load_wells()
            self.date_label.setText(f"Последние закрытые сутки: {data['date']}")
        except Exception as exc:
            self.date_label.setText("Последние закрытые сутки: —")
            self.warning.setText(str(exc))

    @staticmethod
    def _item(value, warning=False):
        text = "—" if value is None else str(value)
        item = QTableWidgetItem(text)
        if warning:
            item.setForeground(QColor("#F6C85F"))
        return item

    def calculate(self) -> None:
        self.calculate_button.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.result = self.service.calculate(
                str(self.scenario.currentData()),
                self.radius.value(),
                self.coefficient.value(),
                self.uniform_debit.value(),
                str(self.target_basis.currentData()),
                self.hours.value(),
            )
            self._fill_result()
            self.export_button.setEnabled(True)
        except Exception as exc:
            self.result = None
            self.export_button.setEnabled(False)
            QMessageBox.critical(self, "Диагностика", str(exc))
        finally:
            QApplication.restoreOverrideCursor()
            self.calculate_button.setEnabled(True)

    def _fill_result(self) -> None:
        result = self.result
        completeness = "полная" if result.metal_estimate_complete else "неполная"
        self.warning.setText("\n".join(dict.fromkeys(result.warnings)))
        self.summary.setText(
            f"РВР требуется на {len(result.recommendations)} скважинах. "
            f"Недополученный дебит: {result.total_lost_debit_m3h:.1f} м³/ч. "
            f"Оценённые потери металла: {result.total_lost_metal_kg_day:.3f} кг/сут. "
            f"Полнота оценки металла: {completeness}."
        )

        self.rvr_table.setRowCount(len(result.recommendations))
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
        for row_index, row in enumerate(result.recommendations):
            affected_labels = [
                f"ПР {item['block_no']} / {item['well_no']}: "
                f"+{item['recoverable_debit_m3h']:.1f} м³/ч"
                for item in row["affected_pumps"]
            ]
            affected = "\n".join(affected_labels)
            if row["kind"] == "VR":
                reason_parts = []
                for item in row["affected_pumps"]:
                    pump = pumps_by_identity.get(
                        (item["block_no"], item["well_no"])
                    )
                    if pump is None:
                        reason_parts.append(
                            f"{item['block_no']} / {item['well_no']} "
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
                        reason_parts.append(
                            f"ПР {item['block_no']} / {item['well_no']} "
                            f"не хватает {pump['injector_gap_m3h']:.1f} м³/ч. "
                            f"РВР этой ВР добавит "
                            f"{item['recoverable_debit_m3h']:.1f} м³/ч"
                            f"{tail}"
                        )
                reason = "\n".join(reason_parts)
                well_label = f"ВР {row['block_no']} / {row['well_no']}"
            else:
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
                well_label = f"ПР {row['block_no']} / {row['well_no']}"
            values = [
                well_label,
                f"{row['current_m3h']:.1f}",
                f"{row['target_m3h']:.1f}",
                affected,
                (
                    "—" if row["recoverable_metal_kg_day"] is None
                    else f"{row['recoverable_metal_kg_day']:.3f}"
                ),
                reason,
            ]
            for column, value in enumerate(values):
                item = self._item(value)
                if column == 0:
                    item.setForeground(
                        QColor("#F6C85F")
                        if row["kind"] == "VR"
                        else QColor("#FFB74D")
                    )
                self.rvr_table.setItem(row_index, column, item)
            self.rvr_table.resizeRowToContents(row_index)

    def export_excel(self) -> None:
        if self.result is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт диагностики", f"diagnostics_{self.result.date}.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            self.exporter.export(path, self.result)
            QMessageBox.information(self, "Экспорт", f"Файл сохранён:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Экспорт", str(exc))
