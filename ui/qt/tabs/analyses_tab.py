from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QDate, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.db.dao import Database
from core.services.analyses import AnalysisService
from ui.qt.dialogs.well_order_dialog import edit_well_order


class MetalHistoryChart(QWidget):
    """Small dependency-free time-series chart for metal analyses."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []
        self._show_metal = True
        self._show_ph = True
        self.setMinimumHeight(260)

    def set_rows(self, rows: list[dict]) -> None:
        self._rows = rows
        self.update()

    def set_visibility(self, show_metal: bool, show_ph: bool) -> None:
        self._show_metal = show_metal
        self._show_ph = show_ph
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#232323"))
        painter.setPen(QPen(QColor("#454545"), 1))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        metal_rows = [row for row in self._rows if row.get("metal_mg_l") is not None]
        ph_rows = [row for row in self._rows if row.get("ph") is not None]
        selected_rows = []
        if self._show_metal:
            selected_rows.extend(metal_rows)
        if self._show_ph:
            selected_rows.extend(ph_rows)
        if not selected_rows:
            painter.setPen(QColor("#A8B0BB"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Нет выбранных данных за период")
            return

        all_dates = [date.fromisoformat(row["date"]) for row in selected_rows]
        first_day = min(all_dates).toordinal()
        last_day = max(all_dates).toordinal()
        day_span = max(last_day - first_day, 1)
        left_margin = 62 if self._show_metal and metal_rows else 35
        right_margin = 62 if self._show_ph and ph_rows else 20
        plot = QRectF(
            left_margin, 28,
            max(20, self.width() - left_margin - right_margin),
            max(20, self.height() - 72),
        )
        painter.setPen(QPen(QColor("#69717D"), 1))
        painter.drawLine(plot.bottomLeft(), plot.topLeft())
        painter.drawLine(plot.bottomLeft(), plot.bottomRight())
        painter.setFont(QFont("Segoe UI", 8))

        def scale(rows: list[dict], key: str, floor_zero: bool) -> tuple[float, float]:
            values = [float(row[key]) for row in rows]
            minimum, maximum = min(values), max(values)
            if maximum == minimum:
                padding = max(abs(maximum) * 0.08, 0.1 if key == "ph" else 1.0)
            else:
                padding = (maximum - minimum) * 0.12
            return (max(0.0, minimum - padding) if floor_zero else minimum - padding, maximum + padding)

        def draw_axis(rows: list[dict], key: str, right: bool) -> tuple[float, float]:
            minimum, maximum = scale(rows, key, True)
            for tick in range(6):
                fraction = tick / 5
                y = plot.bottom() - plot.height() * fraction
                value = minimum + (maximum - minimum) * fraction
                if not right:
                    painter.setPen(QPen(QColor("#3D444D"), 1, Qt.PenStyle.DotLine))
                    painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
                painter.setPen(QColor("#BFC7D5"))
                label_rect = (
                    QRectF(plot.right() + 5, y - 9, 50, 18)
                    if right else QRectF(2, y - 9, plot.left() - 8, 18)
                )
                alignment = Qt.AlignmentFlag.AlignLeft if right else Qt.AlignmentFlag.AlignRight
                painter.drawText(label_rect, alignment, f"{value:.2f}" if key == "ph" else f"{value:.1f}")
            return minimum, maximum

        metal_scale = draw_axis(metal_rows, "metal_mg_l", False) if self._show_metal and metal_rows else None
        ph_scale = draw_axis(ph_rows, "ph", True) if self._show_ph and ph_rows else None

        def x_for(row: dict) -> float:
            ordinal = date.fromisoformat(row["date"]).toordinal()
            return plot.center().x() if first_day == last_day else plot.left() + plot.width() * ((ordinal - first_day) / day_span)

        def draw_series(rows: list[dict], key: str, limits, line_color: str, point_color: str) -> None:
            minimum, maximum = limits
            points = [
                QPointF(
                    x_for(row),
                    plot.bottom() - plot.height() * ((float(row[key]) - minimum) / (maximum - minimum)),
                )
                for row in rows
            ]
            path = QPainterPath(points[0])
            for current in points[1:]:
                path.lineTo(current)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(line_color), 2))
            painter.drawPath(path)
            painter.setBrush(QColor(point_color))
            for current in points:
                painter.drawEllipse(current, 4, 4)

        if metal_scale:
            draw_series(metal_rows, "metal_mg_l", metal_scale, "#4FC1FF", "#F2C94C")
        if ph_scale:
            draw_series(ph_rows, "ph", ph_scale, "#FF8C42", "#8FE388")

        painter.setPen(QColor("#BFC7D5"))
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 6, plot.width() / 2, 20),
            Qt.AlignmentFlag.AlignLeft,
            date.fromordinal(first_day).strftime("%d.%m.%Y"),
        )
        painter.drawText(
            QRectF(plot.center().x(), plot.bottom() + 6, plot.width() / 2, 20),
            Qt.AlignmentFlag.AlignRight,
            date.fromordinal(last_day).strftime("%d.%m.%Y"),
        )
        if metal_scale:
            painter.setPen(QColor("#4FC1FF"))
            painter.drawText(
                QRectF(plot.left(), 5, 150, 20),
                Qt.AlignmentFlag.AlignLeft,
                "● Металл, мг/л",
            )
        if ph_scale:
            painter.setPen(QColor("#FF8C42"))
            painter.drawText(QRectF(plot.right() - 100, 5, 100, 20), Qt.AlignmentFlag.AlignRight, "● pH")


class AnalysesTab(QWidget):
    """Input, history and charts for block and PR-well metal analyses."""

    data_changed = pyqtSignal()

    def __init__(self, db: Database | None = None):
        super().__init__()
        self.db = db or Database()
        self.service = AnalysisService(self.db)
        self._history_rows: list[dict] = []
        self._loading = False
        self._build_ui()
        self.reload_structure()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 7, 8, 8)
        root.setSpacing(7)

        title = QLabel("Анализы продуктивного раствора ПР")
        title.setStyleSheet("font-size:18px;font-weight:700;")
        root.addWidget(title)

        context = QGroupBox("Объект анализа")
        context_layout = QHBoxLayout(context)
        context_layout.addWidget(QLabel("Блок:"))
        self.block_combo = QComboBox()
        self.block_combo.currentIndexChanged.connect(self._block_changed)
        context_layout.addWidget(self.block_combo, 1)
        context_layout.addWidget(QLabel("Вид анализа:"))
        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Общий ПР по блоку", "block")
        self.scope_combo.addItem("По скважине ПР", "well")
        self.scope_combo.currentIndexChanged.connect(self._scope_changed)
        context_layout.addWidget(self.scope_combo)
        context_layout.addWidget(QLabel("Скважина ПР:"))
        self.well_combo = QComboBox()
        self.well_combo.currentIndexChanged.connect(self.refresh_history)
        context_layout.addWidget(self.well_combo, 1)
        order = QPushButton("Порядок ПР")
        order.clicked.connect(self._edit_well_order)
        context_layout.addWidget(order)
        root.addWidget(context)

        entry = QGroupBox("Новый анализ")
        entry_layout = QHBoxLayout(entry)
        self.analysis_date = QDateEdit(QDate.currentDate())
        self.analysis_date.setCalendarPopup(True)
        self.analysis_date.setDisplayFormat("dd.MM.yyyy")
        self.metal_value = QLineEdit()
        self.metal_value.setPlaceholderText("мг/л, необязательно")
        self.ph_value = QLineEdit()
        self.ph_value.setPlaceholderText("0–14, необязательно")
        self.sample_no = QLineEdit()
        self.sample_no.setPlaceholderText("необязательно")
        self.lab_name = QLineEdit()
        self.lab_name.setPlaceholderText("необязательно")
        self.note = QLineEdit()
        self.note.setPlaceholderText("необязательно")
        for label, widget, stretch in (
            ("Дата:", self.analysis_date, 0),
            ("Металл:", self.metal_value, 0),
            ("pH:", self.ph_value, 0),
            ("№ пробы:", self.sample_no, 1),
            ("Лаборатория:", self.lab_name, 1),
            ("Примечание:", self.note, 2),
        ):
            entry_layout.addWidget(QLabel(label))
            entry_layout.addWidget(widget, stretch)
        save = QPushButton("Добавить анализ")
        save.clicked.connect(self.add_analysis)
        entry_layout.addWidget(save)
        root.addWidget(entry)

        period = QHBoxLayout()
        period.addWidget(QLabel("История и график:"))
        self.all_time = QCheckBox("За всё время")
        self.all_time.setChecked(True)
        self.all_time.toggled.connect(self._period_toggled)
        period.addWidget(self.all_time)
        self.show_metal = QCheckBox("Металл")
        self.show_metal.setChecked(True)
        self.show_ph = QCheckBox("pH")
        self.show_ph.setChecked(True)
        period.addWidget(self.show_metal)
        period.addWidget(self.show_ph)
        period.addWidget(QLabel("с"))
        self.date_from = QDateEdit(QDate.currentDate().addYears(-1))
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("dd.MM.yyyy")
        self.date_from.dateChanged.connect(self.refresh_history)
        period.addWidget(self.date_from)
        period.addWidget(QLabel("по"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        self.date_to.dateChanged.connect(self.refresh_history)
        period.addWidget(self.date_to)
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.refresh_history)
        period.addWidget(refresh)
        period.addStretch()
        self.last_value = QLabel("Последний анализ: —")
        self.last_value.setStyleSheet("font-weight:650;color:#DDE7F0;")
        period.addWidget(self.last_value)
        root.addLayout(period)

        self.chart = MetalHistoryChart()
        self.show_metal.toggled.connect(self._update_chart_visibility)
        self.show_ph.toggled.connect(self._update_chart_visibility)
        root.addWidget(self.chart, 1)

        self.history_table = QTableWidget(0, 8)
        self.history_table.setHorizontalHeaderLabels(
            ("Дата", "Блок", "Объект", "Металл, мг/л", "pH", "№ пробы", "Лаборатория", "Примечание")
        )
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.history_table, 1)
        delete = QPushButton("Удалить выбранный анализ")
        delete.clicked.connect(self.delete_analysis)
        delete_row = QHBoxLayout()
        delete_row.addStretch()
        delete_row.addWidget(delete)
        root.addLayout(delete_row)
        self._period_toggled(True)

    def reload_structure(self) -> None:
        selected = self.block_combo.currentData()
        self._loading = True
        self.block_combo.clear()
        for block in self.service.list_blocks():
            self.block_combo.addItem(block["block_no"], block["id"])
        if selected is not None:
            index = self.block_combo.findData(selected)
            if index >= 0:
                self.block_combo.setCurrentIndex(index)
        self._loading = False
        self._block_changed()

    def _block_changed(self, _index=None) -> None:
        if self._loading:
            return
        selected = self.well_combo.currentData()
        self.well_combo.blockSignals(True)
        self.well_combo.clear()
        block_id = self.block_combo.currentData()
        if block_id is not None:
            for well in self.service.list_pr_wells(block_id):
                self.well_combo.addItem(well["well_no"], well["id"])
        if selected is not None:
            index = self.well_combo.findData(selected)
            if index >= 0:
                self.well_combo.setCurrentIndex(index)
        self.well_combo.blockSignals(False)
        self._scope_changed()

    def _scope_changed(self, _index=None) -> None:
        is_well = self.scope_combo.currentData() == "well"
        self.well_combo.setEnabled(is_well)
        self.refresh_history()

    def _edit_well_order(self) -> None:
        block_id = self.block_combo.currentData()
        if edit_well_order(self, self.db, block_id, "analyses", "PR"):
            self._block_changed()

    def _period_toggled(self, checked: bool) -> None:
        self.date_from.setEnabled(not checked)
        self.date_to.setEnabled(not checked)
        self.refresh_history()

    def _update_chart_visibility(self, _checked=None) -> None:
        self.chart.set_visibility(self.show_metal.isChecked(), self.show_ph.isChecked())

    def _selected_well_id(self) -> int | None:
        return self.well_combo.currentData() if self.scope_combo.currentData() == "well" else None

    def add_analysis(self) -> None:
        block_id = self.block_combo.currentData()
        well_id = self._selected_well_id()
        if block_id is None:
            QMessageBox.information(self, "Анализы", "Выберите блок")
            return
        if self.scope_combo.currentData() == "well" and well_id is None:
            QMessageBox.information(self, "Анализы", "В блоке нет выбранной скважины ПР")
            return
        try:
            metal = self._optional_number(self.metal_value, "содержания металла")
            ph = self._optional_number(self.ph_value, "pH")
            self.service.add_solution_analysis(
                self.analysis_date.date().toString("yyyy-MM-dd"),
                int(block_id),
                metal,
                ph,
                int(well_id) if well_id is not None else None,
                self.sample_no.text(),
                self.lab_name.text(),
                self.note.text(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Ошибка сохранения", str(error))
            return
        self.sample_no.clear()
        self.lab_name.clear()
        self.note.clear()
        self.metal_value.clear()
        self.ph_value.clear()
        self.refresh_history()
        self.data_changed.emit()

    @staticmethod
    def _optional_number(field: QLineEdit, name: str) -> float | None:
        text = field.text().strip().replace(",", ".")
        if not text:
            return None
        try:
            return float(text)
        except ValueError as error:
            raise ValueError(f"Некорректное значение {name}") from error

    def refresh_history(self, _value=None) -> None:
        if self._loading or not hasattr(self, "chart"):
            return
        block_id = self.block_combo.currentData()
        well_id = self._selected_well_id()
        if block_id is None or (self.scope_combo.currentData() == "well" and well_id is None):
            rows = []
        else:
            rows = self.service.history(
                int(block_id),
                int(well_id) if well_id is not None else None,
                None if self.all_time.isChecked() else self.date_from.date().toString("yyyy-MM-dd"),
                None if self.all_time.isChecked() else self.date_to.date().toString("yyyy-MM-dd"),
            )
        self._history_rows = rows
        self.chart.set_rows(rows)
        self._update_chart_visibility()
        self.history_table.setRowCount(len(rows))
        for table_row, analysis in enumerate(reversed(rows)):
            values = (
                QDate.fromString(analysis["date"], "yyyy-MM-dd").toString("dd.MM.yyyy"),
                analysis["block_no"],
                analysis["well_no"] or "Общий ПР блока",
                "" if analysis["metal_mg_l"] is None else f"{float(analysis['metal_mg_l']):.3f}",
                "" if analysis["ph"] is None else f"{float(analysis['ph']):.3f}",
                analysis["sample_no"] or "",
                analysis["lab_name"] or "",
                analysis["note"] or "",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, analysis["id"])
                self.history_table.setItem(table_row, column, item)
        if rows:
            latest_metal = next((row for row in reversed(rows) if row["metal_mg_l"] is not None), None)
            latest_ph = next((row for row in reversed(rows) if row["ph"] is not None), None)
            parts = []
            if latest_metal:
                parts.append(f"металл {float(latest_metal['metal_mg_l']):.3f} мг/л ({latest_metal['date']})")
            if latest_ph:
                parts.append(f"pH {float(latest_ph['ph']):.3f} ({latest_ph['date']})")
            self.last_value.setText("Последние: " + "; ".join(parts))
        else:
            self.last_value.setText("Последний анализ: —")

    def delete_analysis(self) -> None:
        row = self.history_table.currentRow()
        item = self.history_table.item(row, 0) if row >= 0 else None
        if item is None:
            QMessageBox.information(self, "Анализы", "Выберите анализ в таблице")
            return
        if QMessageBox.question(
            self, "Удаление анализа", "Удалить выбранный анализ?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.service.delete_metal_analysis(int(item.data(Qt.ItemDataRole.UserRole)))
        self.refresh_history()
        self.data_changed.emit()
