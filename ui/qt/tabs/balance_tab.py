from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.services.balance import BalanceService, INFLUENCE_MODELS
from adapters.reporting.balance import BalanceScenarioExporter


class BalanceTab(QWidget):
    data_changed = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.service = BalanceService(db)
        self.exporter = BalanceScenarioExporter()
        self._data: dict | None = None
        self._result = None
        self._build_ui()
        self.reload()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        title = QLabel("Расчёт баланса добычного полигона")
        title.setStyleSheet("font-size:20px;font-weight:700;")
        root.addWidget(title)

        controls = QGroupBox("Параметры выбранного сценария")
        controls_layout = QHBoxLayout(controls)
        self.date_label = QLabel("Последние закрытые сутки: —")
        self.date_label.setMinimumWidth(250)
        controls_layout.addWidget(self.date_label)

        scenario_form = QFormLayout()
        self.scenario = QComboBox()
        self.scenario.setMinimumWidth(310)
        for direction, prefix in (
            ("forward", "Закачные по фактическим дебитам ПР"),
            ("reverse", "Дебиты ПР по фактической закачке"),
            ("uniform", "Закачные при едином дебите ПР"),
        ):
            for model, model_title in INFLUENCE_MODELS.items():
                self.scenario.addItem(
                    f"{prefix} — {model_title}",
                    f"{direction}_{model}",
                )
        self.scenario.currentIndexChanged.connect(self._scenario_changed)
        scenario_form.addRow("Сценарий", self.scenario)
        controls_layout.addLayout(scenario_form)

        form = QFormLayout()
        self.radius = QDoubleSpinBox()
        self.radius.setRange(0.1, 100000.0)
        self.radius.setDecimals(1)
        self.radius.setSingleStep(10.0)
        self.radius.setValue(90.0)
        self.radius.setSuffix(" м")
        form.addRow("Радиус влияния", self.radius)
        controls_layout.addLayout(form)

        form2 = QFormLayout()
        self.coefficient = QDoubleSpinBox()
        self.coefficient.setRange(0.1, 10.0)
        self.coefficient.setDecimals(2)
        self.coefficient.setSingleStep(0.01)
        self.coefficient.setValue(1.03)
        form2.addRow("Закачка / откачка", self.coefficient)
        controls_layout.addLayout(form2)

        form3 = QFormLayout()
        self.uniform_debit = QDoubleSpinBox()
        self.uniform_debit.setRange(0.0, 10000.0)
        self.uniform_debit.setDecimals(1)
        self.uniform_debit.setSingleStep(0.1)
        self.uniform_debit.setValue(7.0)
        self.uniform_debit.setSuffix(" м³/ч")
        form3.addRow("Единый дебит ПР", self.uniform_debit)
        controls_layout.addLayout(form3)

        controls_layout.addStretch()
        self.calculate_button = QPushButton("Рассчитать сценарий")
        self.calculate_button.setStyleSheet("font-weight:700;padding:8px 16px;")
        self.calculate_button.clicked.connect(self.calculate)
        controls_layout.addWidget(self.calculate_button)
        self.export_button = QPushButton("Экспорт в Excel")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_excel)
        controls_layout.addWidget(self.export_button)
        root.addWidget(controls)
        self._scenario_changed()

        self.warning_label = QLabel()
        self.warning_label.setWordWrap(True)
        self.warning_label.setStyleSheet("color:#F6C85F;")
        root.addWidget(self.warning_label)

        self.details = QTabWidget()
        self.details.addTab(self._build_summary_page(), "Результат сценария")
        self.details.addTab(self._build_pumps_page(), "Откачные")
        self.details.addTab(self._build_injectors_page(), "Закачные")
        self.details.addTab(self._build_links_page(), "Распределение раствора")
        self.details.addTab(self._build_limits_page(), "Ограничения скважин")
        self.details.currentChanged.connect(self._detail_tab_changed)
        root.addWidget(self.details, 1)

    def _build_summary_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.result_title = QLabel("Выберите сценарий")
        self.result_title.setStyleSheet("font-size:17px;font-weight:700;")
        layout.addWidget(self.result_title)
        self.result_message = QLabel()
        self.result_message.setWordWrap(True)
        layout.addWidget(self.result_message)
        self.result_totals = QLabel()
        self.result_totals.setWordWrap(True)
        layout.addWidget(self.result_totals)
        self.result_warnings = QLabel()
        self.result_warnings.setWordWrap(True)
        self.result_warnings.setStyleSheet("color:#F6C85F;")
        layout.addWidget(self.result_warnings)
        layout.addStretch()
        return page

    def _new_table(self, headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        table.horizontalHeader().setDefaultSectionSize(145)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    def _build_pumps_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.pumps_table = self._new_table([
            "Блок", "ПР", "Факт", "Текущий максимум", "Расчётный дебит",
            "Требуется раствора", "Поступает", "Обеспеченность", "Дефицит",
            "Состояние",
        ])
        layout.addWidget(self.pumps_table)
        return page

    def _build_injectors_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.injectors_table = self._new_table([
            "Блок", "ВР", "Факт", "Действующий регламент",
            "Текущий максимум", "Расчёт", "Состояние",
        ])
        layout.addWidget(self.injectors_table)
        return page

    def _build_links_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.links_table = self._new_table([
            "Закачная", "Блок ВР", "Откачная", "Блок ПР",
            "Расстояние, м", "Коэффициент влияния", "Поступление, м³/ч",
        ])
        layout.addWidget(self.links_table)
        return page

    def _build_limits_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Укажите текущий максимум только для ограниченных скважин. "
            "Пустая ячейка означает отсутствие ограничения."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        limit_tabs = QTabWidget()
        injector_page = QWidget()
        injector_layout = QVBoxLayout(injector_page)
        self.limits_table = QTableWidget(0, 5)
        self.limits_table.setHorizontalHeaderLabels([
            "Блок", "ВР", "Факт за закрытые сутки",
            "Действующий регламент", "Максимальная текущая приемистость",
        ])
        self.limits_table.verticalHeader().setVisible(False)
        self.limits_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self.limits_table.horizontalHeader().setDefaultSectionSize(180)
        self.limits_table.horizontalHeader().setStretchLastSection(True)
        injector_layout.addWidget(self.limits_table)
        limit_tabs.addTab(injector_page, "Закачные")

        pump_page = QWidget()
        pump_layout = QVBoxLayout(pump_page)
        self.pump_limits_table = QTableWidget(0, 5)
        self.pump_limits_table.setHorizontalHeaderLabels([
            "Блок", "ПР", "Факт за закрытые сутки",
            "Действующий регламент", "Максимальный текущий дебит",
        ])
        self.pump_limits_table.verticalHeader().setVisible(False)
        self.pump_limits_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self.pump_limits_table.horizontalHeader().setDefaultSectionSize(180)
        self.pump_limits_table.horizontalHeader().setStretchLastSection(True)
        pump_layout.addWidget(self.pump_limits_table)
        limit_tabs.addTab(pump_page, "Откачные")
        layout.addWidget(limit_tabs)
        buttons = QHBoxLayout()
        buttons.addStretch()
        save = QPushButton("Сохранить ограничения")
        save.clicked.connect(self._save_limits)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        return page

    @staticmethod
    def _item(text: str, editable: bool = False) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        if not editable:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item

    @staticmethod
    def _number(value) -> str:
        return "—" if value is None else f"{float(value):.1f}"

    def reload(self) -> None:
        try:
            self._data = self.service.load_wells()
        except Exception as error:
            self._data = None
            self.date_label.setText("Последние закрытые сутки: ошибка")
            self.warning_label.setText(str(error))
            return
        day = self._data["date"]
        self.date_label.setText(f"Последние закрытые сутки: {day or 'не найдены'}")
        warnings = []
        if self._data["missing_coordinates"]:
            warnings.append(
                "Без координат: " + ", ".join(self._data["missing_coordinates"])
            )
        if self._data["missing_readings"]:
            warnings.append(
                "Без суточного показателя: "
                + ", ".join(self._data["missing_readings"])
            )
        self.warning_label.setText("\n".join(warnings))
        self._fill_limits()
        self._result = None
        self.export_button.setEnabled(False)
        self.result_title.setText("Выберите и рассчитайте один сценарий")
        self.result_message.setText(
            "Расчёт не запускается автоматически, чтобы не задерживать открытие приложения."
        )
        self.result_totals.clear()
        self.result_warnings.clear()
        self.pumps_table.setRowCount(0)
        self.injectors_table.setRowCount(0)
        self.links_table.setRowCount(0)

    def _fill_limits(self) -> None:
        injectors = self._data["injectors"] if self._data else []
        self.limits_table.setRowCount(len(injectors))
        for row_index, injector in enumerate(injectors):
            block = self._item(injector.block_no)
            block.setData(Qt.ItemDataRole.UserRole, injector.id)
            self.limits_table.setItem(row_index, 0, block)
            self.limits_table.setItem(row_index, 1, self._item(injector.well_no))
            self.limits_table.setItem(
                row_index, 2, self._item(self._number(injector.fact_m3h))
            )
            self.limits_table.setItem(
                row_index, 3, self._item(self._number(injector.regulation_m3h))
            )
            self.limits_table.setItem(
                row_index, 4,
                self._item(self._number(injector.max_current_m3h), editable=True),
            )
        pumps = self._data["pumps"] if self._data else []
        self.pump_limits_table.setRowCount(len(pumps))
        for row_index, pump in enumerate(pumps):
            block = self._item(pump.block_no)
            block.setData(Qt.ItemDataRole.UserRole, pump.id)
            self.pump_limits_table.setItem(row_index, 0, block)
            self.pump_limits_table.setItem(
                row_index, 1, self._item(pump.well_no)
            )
            self.pump_limits_table.setItem(
                row_index, 2, self._item(self._number(pump.fact_m3h))
            )
            self.pump_limits_table.setItem(
                row_index, 3, self._item(self._number(pump.regulation_m3h))
            )
            self.pump_limits_table.setItem(
                row_index, 4,
                self._item(self._number(pump.max_current_m3h), editable=True),
            )

    def _save_limits(self) -> None:
        try:
            for row in range(self.limits_table.rowCount()):
                well_id = int(
                    self.limits_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
                )
                text = self.limits_table.item(row, 4).text().strip()
                if text in ("", "—"):
                    value = None
                else:
                    value = float(text.replace(",", "."))
                self.service.save_limit(well_id, value)
            for row in range(self.pump_limits_table.rowCount()):
                well_id = int(
                    self.pump_limits_table.item(row, 0).data(
                        Qt.ItemDataRole.UserRole
                    )
                )
                text = self.pump_limits_table.item(row, 4).text().strip()
                value = (
                    None if text in ("", "—")
                    else float(text.replace(",", "."))
                )
                self.service.save_pump_limit(well_id, value)
        except (TypeError, ValueError) as error:
            QMessageBox.critical(
                self, "Ошибка ограничения",
                f"Введите число с точностью до одного знака: {error}",
            )
            return
        except Exception as error:
            QMessageBox.critical(self, "Ошибка ограничения", str(error))
            return
        self.data_changed.emit()
        self.reload()

    def calculate(self) -> None:
        self.calculate_button.setEnabled(False)
        old_text = self.calculate_button.text()
        self.calculate_button.setText("Расчёт…")
        QApplication.processEvents()
        try:
            self._data, self._result = self.service.calculate_one(
                str(self.scenario.currentData()),
                self.radius.value(),
                self.coefficient.value(),
                self.uniform_debit.value(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Расчёт баланса", str(error))
            return
        finally:
            self.calculate_button.setText(old_text)
            self.calculate_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self._show_result(self._result)

    def _scenario_changed(self) -> None:
        key = str(self.scenario.currentData() or "")
        self.uniform_debit.setEnabled(key.startswith("uniform_"))

    def _show_result(self, result) -> None:
        self.result_title.setText(result.title)
        self.result_message.setText(result.message)
        status_color = {
            "ok": "#65D695",
            "acceptable": "#F6C85F",
            "infeasible": "#FF7B86",
        }.get(result.status, "#FFFFFF")
        self.result_message.setStyleSheet(f"color:{status_color};")
        self.result_totals.setText(
            f"Откачка: {result.total_pump_m3h:.1f} м³/ч    "
            f"Требуется закачки: {result.total_required_injection_m3h:.1f} м³/ч    "
            f"Назначено: {result.total_injection_m3h:.1f} м³/ч    "
            f"Дефицит: {result.deficit_m3h:.1f} м³/ч    "
            f"Неиспользовано: {result.unused_injection_m3h:.1f} м³/ч"
        )
        self.result_warnings.setText("\n".join(result.warnings))
        # Не создаём тысячи невидимых ячеек. Каждая таблица заполняется,
        # когда пользователь действительно открывает соответствующую вкладку.
        self.pumps_table.setRowCount(0)
        self.injectors_table.setRowCount(0)
        self.links_table.setRowCount(0)
        self._detail_tab_changed(self.details.currentIndex())

    def _detail_tab_changed(self, index: int) -> None:
        if self._result is None:
            return
        if index == 1 and self.pumps_table.rowCount() == 0:
            self._fill_result_pumps(self._result.pumps)
        elif index == 2 and self.injectors_table.rowCount() == 0:
            self._fill_result_injectors(self._result.injectors)
        elif index == 3 and self.links_table.rowCount() == 0:
            self._fill_result_links(self._result)

    def export_excel(self) -> None:
        if self._result is None or not self._data or not self._data.get("date"):
            QMessageBox.information(
                self, "Экспорт в Excel", "Сначала рассчитайте выбранный сценарий."
            )
            return
        default_name = (
            f"Баланс_{self._data['date']}_{self._result.key}.xlsx"
        )
        path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Экспорт сценария баланса",
            default_name,
            "Excel (*.xlsx)",
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            self.exporter.export(
                path,
                self._data["date"],
                self._result,
                self.radius.value(),
                self.coefficient.value(),
                self.uniform_debit.value(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Экспорт в Excel", str(error))
            return
        QMessageBox.information(
            self, "Экспорт в Excel", f"Сценарий сохранён:\n{path}"
        )

    def _fill_result_pumps(self, rows: list[dict]) -> None:
        self.pumps_table.setUpdatesEnabled(False)
        self.pumps_table.blockSignals(True)
        try:
            self.pumps_table.setRowCount(len(rows))
            for row_index, row in enumerate(rows):
                state = (
                    "Достигнут текущий максимум"
                    if row["at_limit"]
                    else (
                        "Ограничение задано"
                        if row["max_current_m3h"] is not None
                        else "Без ограничения"
                    )
                )
                values = [
                    row["block_no"], row["well_no"], self._number(row["fact_m3h"]),
                    self._number(row["max_current_m3h"]),
                    self._number(row["debit_m3h"]),
                    self._number(row["required_injection_m3h"]),
                    self._number(row["supplied_m3h"]),
                    f"{row['coverage_percent']:.1f} %",
                    self._number(row["deficit_m3h"]),
                    state,
                ]
                for column, value in enumerate(values):
                    item = self._item(value)
                    if column == 7:
                        item.setForeground(
                            QColor(
                                "#65D695"
                                if row["coverage_percent"] == 100.0 else "#FF7B86"
                            )
                        )
                    if column == 9 and row["at_limit"]:
                        item.setForeground(QColor("#F6C85F"))
                    self.pumps_table.setItem(row_index, column, item)
        finally:
            self.pumps_table.blockSignals(False)
            self.pumps_table.setUpdatesEnabled(True)
            self.pumps_table.viewport().update()

    def _fill_result_injectors(self, rows: list[dict]) -> None:
        self.injectors_table.setUpdatesEnabled(False)
        self.injectors_table.blockSignals(True)
        try:
            self.injectors_table.setRowCount(len(rows))
            for row_index, row in enumerate(rows):
                state = (
                    "Достигнут текущий максимум"
                    if row["at_limit"]
                    else (
                        "Ограничение задано"
                        if row["max_current_m3h"] is not None
                        else "Без ограничения"
                    )
                )
                values = [
                    row["block_no"], row["well_no"], self._number(row["fact_m3h"]),
                    self._number(row["regulation_m3h"]),
                    self._number(row["max_current_m3h"]),
                    self._number(row["calculated_m3h"]), state,
                ]
                for column, value in enumerate(values):
                    item = self._item(value)
                    if column == 6 and row["at_limit"]:
                        item.setForeground(QColor("#F6C85F"))
                    self.injectors_table.setItem(row_index, column, item)
        finally:
            self.injectors_table.blockSignals(False)
            self.injectors_table.setUpdatesEnabled(True)
            self.injectors_table.viewport().update()

    def _fill_result_links(self, result) -> None:
        pumps_by_id = {row["id"]: row for row in result.pumps}
        injectors_by_id = {row["id"]: row for row in result.injectors}
        pump_names = {row["id"]: row["well_no"] for row in result.pumps}
        injector_names = {row["id"]: row["well_no"] for row in result.injectors}
        rows = sorted(
            result.links,
            key=lambda row: (injector_names.get(row["injector_id"], ""), -row["flow_m3h"]),
        )
        self.links_table.setUpdatesEnabled(False)
        self.links_table.blockSignals(True)
        try:
            self.links_table.setRowCount(len(rows))
            for row_index, row in enumerate(rows):
                values = [
                    injector_names.get(row["injector_id"], str(row["injector_id"])),
                    injectors_by_id.get(row["injector_id"], {}).get("block_no", ""),
                    pump_names.get(row["pump_id"], str(row["pump_id"])),
                    pumps_by_id.get(row["pump_id"], {}).get("block_no", ""),
                    f"{row['distance_m']:.1f}",
                    f"{row['weight']:.6f}",
                    f"{row['flow_m3h']:.1f}",
                ]
                for column, value in enumerate(values):
                    self.links_table.setItem(row_index, column, self._item(value))
        finally:
            self.links_table.blockSignals(False)
            self.links_table.setUpdatesEnabled(True)
            self.links_table.viewport().update()
