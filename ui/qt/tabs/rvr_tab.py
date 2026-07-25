from __future__ import annotations

from datetime import date, timedelta

from PyQt6.QtCore import QDate, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QColorDialog,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.services.rvr import RvrService
from core.services.dashboard import DashboardService


def _set_combo_data(combo: QComboBox, value) -> None:
    index = combo.findData(value)
    combo.setCurrentIndex(index if index >= 0 else 0)


class RvrTypeDialog(QDialog):
    def __init__(self, row: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Вид РВР")
        self.resize(460, 180)
        form = QFormLayout(self)
        self.name = QLineEdit(row["name"] if row else "")
        self.code = QLineEdit(row["short_code"] if row else "")
        self.color = QLineEdit(
            row.get("default_color") if row else "#2F80ED"
        )
        color_row = QHBoxLayout()
        color_row.addWidget(self.color, 1)
        choose = QPushButton("Выбрать цвет")
        choose.clicked.connect(self.choose_color)
        color_row.addWidget(choose)
        form.addRow("Наименование *", self.name)
        form.addRow("Краткое обозначение *", self.code)
        form.addRow("Цвет *", color_row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def choose_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.color.text()), self)
        if color.isValid():
            self.color.setText(color.name().upper())

    def values(self) -> tuple[str, str, str]:
        return self.name.text(), self.code.text(), self.color.text()


class RvrEventDialog(QDialog):
    def __init__(self, service: RvrService, row: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.setWindowTitle("Редактирование РВР")
        self.resize(520, 250)
        form = QFormLayout(self)
        self.day = QDateEdit()
        self.day.setCalendarPopup(True)
        parsed = date.fromisoformat(row["date"])
        self.day.setDate(QDate(parsed.year, parsed.month, parsed.day))
        self.block = QComboBox()
        for block in service.list_blocks():
            self.block.addItem(block["block_no"], block["id"])
        _set_combo_data(self.block, row["block_id"])
        self.well = QComboBox()
        self.block.currentIndexChanged.connect(self.load_wells)
        self.kind = QComboBox()
        for item in service.list_types():
            self.kind.addItem(
                f"{item['short_code']} — {item['name']}", item["id"]
            )
        _set_combo_data(self.kind, row["rvr_type_id"])
        self.note = QLineEdit(row.get("note") or "")
        self.load_wells(row["well_id"])
        form.addRow("Дата", self.day)
        form.addRow("Блок", self.block)
        form.addRow("Скважина", self.well)
        form.addRow("Вид РВР", self.kind)
        form.addRow("Комментарий", self.note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def load_wells(self, selected=None) -> None:
        old = selected if isinstance(selected, int) else self.well.currentData()
        self.well.clear()
        for well in self.service.list_wells(self.block.currentData()):
            self.well.addItem(
                f"{well['well_type']} — {well['well_no']}", well["id"]
            )
        _set_combo_data(self.well, old)

    def values(self) -> tuple[str, int, int, str]:
        return (
            self.day.date().toString("yyyy-MM-dd"),
            int(self.well.currentData()),
            int(self.kind.currentData()),
            self.note.text(),
        )


class EffectivenessChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.analysis: dict | None = None
        self.setMinimumHeight(230)

    def set_analysis(self, analysis: dict | None) -> None:
        self.analysis = analysis
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#202020"))
        area = self.rect().adjusted(52, 18, -18, -38)
        painter.setPen(QColor("#D8D8D8"))
        if not self.analysis or not self.analysis["points"]:
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Недостаточно суточных данных для графика",
            )
            return
        points = self.analysis["points"]
        dates = [date.fromisoformat(item["date"]) for item in points]
        values = [float(item["value"]) for item in points]
        first_day, last_day = min(dates), max(dates)
        span = max((last_day - first_day).days, 1)
        low, high = min(values), max(values)
        padding = max((high - low) * 0.12, 0.2)
        low -= padding
        high += padding

        def position(day, value) -> QPointF:
            x = area.left() + (day - first_day).days / span * area.width()
            y = area.bottom() - (value - low) / (high - low) * area.height()
            return QPointF(x, y)

        painter.setPen(QPen(QColor("#454545"), 1))
        for step in range(5):
            y = area.top() + step * area.height() / 4
            painter.drawLine(area.left(), int(y), area.right(), int(y))
            value = high - step * (high - low) / 4
            painter.setPen(QColor("#BEBEBE"))
            painter.drawText(
                QRectF(0, y - 9, 48, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{value:.1f}",
            )
            painter.setPen(QPen(QColor("#454545"), 1))

        marker_dates = {}
        for marker in self.analysis["markers"]:
            marker_dates.setdefault(marker["date"], []).append(marker)
        for marker_day_text, markers in marker_dates.items():
            marker_day = date.fromisoformat(marker_day_text)
            if not first_day <= marker_day <= last_day:
                continue
            x = position(marker_day, low).x()
            color = QColor(markers[0]["color"])
            painter.setPen(QPen(color, 2, Qt.PenStyle.DashLine))
            painter.drawLine(int(x), area.top(), int(x), area.bottom())
            painter.setPen(color.lighter(135))
            painter.drawText(
                QRectF(x + 3, area.top(), 100, 20),
                " / ".join(item["short_code"] for item in markers),
            )

        polyline = QPolygonF(
            [position(day, value) for day, value in zip(dates, values)]
        )
        painter.setPen(QPen(QColor("#4FC1FF"), 2))
        painter.drawPolyline(polyline)
        painter.setBrush(QColor("#4FC1FF"))
        for point in polyline:
            painter.drawEllipse(point, 3.2, 3.2)
        painter.setPen(QColor("#C8C8C8"))
        for day, alignment in (
            (first_day, Qt.AlignmentFlag.AlignLeft),
            (last_day, Qt.AlignmentFlag.AlignRight),
        ):
            painter.drawText(
                QRectF(area.left(), area.bottom() + 8, area.width(), 20),
                alignment,
                day.strftime("%d.%m.%Y"),
            )


class RvrTab(QWidget):
    data_changed = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = RvrService(db)
        self.open_day = date.fromisoformat(
            DashboardService(db).get_open_date()
        )
        self._input_event_ids: list[int | None] = []
        self._journal_rows: list[dict] = []
        self._type_rows: list[dict] = []
        self._input_loading = False
        self._journal_loaded = False
        root = QVBoxLayout(self)
        title = QLabel("Ремонтно-восстановительные работы")
        title.setStyleSheet("font-size:20px;font-weight:700;")
        root.addWidget(title)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_input_page(), "Ввод РВР за сутки")
        self.tabs.addTab(self._build_journal_page(), "Журнал и эффективность")
        self.tabs.addTab(self._build_types_page(), "Виды РВР")
        self.tabs.currentChanged.connect(self._inner_tab_changed)
        root.addWidget(self.tabs, 1)
        self.reload_all()

    def _inner_tab_changed(self, index: int) -> None:
        if index == 2:
            self.refresh_types()

    def _build_input_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        top = QHBoxLayout()
        top.addWidget(QLabel("Дата суток:"))
        self.input_day = QDateEdit()
        self.input_day.setCalendarPopup(True)
        initial = self.open_day
        self.input_day.setDate(QDate(initial.year, initial.month, initial.day))
        self.input_day.dateChanged.connect(self.refresh_input)
        top.addWidget(self.input_day)
        self.input_status = QLabel()
        top.addWidget(self.input_status)
        top.addStretch()
        add = QPushButton("Добавить строку")
        add.clicked.connect(self.add_input_row)
        top.addWidget(add)
        self.delete_input_button = QPushButton("Удалить выбранную")
        self.delete_input_button.clicked.connect(self.delete_input_row)
        top.addWidget(self.delete_input_button)
        layout.addLayout(top)
        layout.addWidget(QLabel(
            "Выберите блок, скважину и вид РВР. Запись сохраняется автоматически."
        ))
        self.input_table = QTableWidget(0, 5)
        self.input_table.setHorizontalHeaderLabels(
            ("Блок", "Скважина", "Вид РВР", "Комментарий", "Состояние")
        )
        self.input_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.input_table.verticalHeader().hide()
        header = self.input_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.input_table, 1)
        return page

    def _build_journal_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        filters = QHBoxLayout()
        self.journal_from = QDateEdit()
        self.journal_to = QDateEdit()
        for widget in (self.journal_from, self.journal_to):
            widget.setCalendarPopup(True)
            widget.dateChanged.connect(self._journal_filters_changed)
        today = self.open_day
        start = today - timedelta(days=29)
        self.journal_from.setDate(QDate(start.year, start.month, start.day))
        self.journal_to.setDate(QDate(today.year, today.month, today.day))
        self.journal_type = QComboBox()
        self.journal_type.currentIndexChanged.connect(self._journal_filters_changed)
        self.journal_block = QComboBox()
        self.journal_block.currentIndexChanged.connect(self._journal_block_changed)
        self.journal_well = QComboBox()
        self.journal_well.currentIndexChanged.connect(self._journal_filters_changed)
        filters.addWidget(QLabel("Период:"))
        filters.addWidget(self.journal_from)
        filters.addWidget(QLabel("—"))
        filters.addWidget(self.journal_to)
        filters.addWidget(QLabel("Вид:"))
        filters.addWidget(self.journal_type)
        filters.addWidget(QLabel("Блок:"))
        filters.addWidget(self.journal_block)
        filters.addWidget(QLabel("Скважина:"))
        filters.addWidget(self.journal_well)
        load = QPushButton("Прочитать записи")
        load.clicked.connect(self.load_journal)
        filters.addWidget(load)
        export = QPushButton("Экспорт в Excel")
        export.clicked.connect(self.export_journal)
        filters.addWidget(export)
        filters.addStretch()
        edit = QPushButton("Редактировать")
        edit.clicked.connect(self.edit_journal_event)
        delete = QPushButton("Удалить")
        delete.clicked.connect(self.delete_journal_event)
        filters.addWidget(edit)
        filters.addWidget(delete)
        layout.addLayout(filters)
        structure_filters = QHBoxLayout()
        structure_filters.addWidget(QLabel("Дополнительные фильтры:"))
        self.journal_flank = QComboBox()
        self.journal_warehouse = QComboBox()
        self.journal_cell = QComboBox()
        self.journal_site = QComboBox()
        for combo in (
            self.journal_flank,
            self.journal_warehouse,
            self.journal_cell,
            self.journal_site,
        ):
            combo.currentIndexChanged.connect(self._journal_filters_changed)
            structure_filters.addWidget(combo)
        structure_filters.addStretch()
        layout.addLayout(structure_filters)
        self.journal_status = QLabel(
            "Записи не загружены. Выберите период и нажмите «Прочитать записи»."
        )
        self.journal_status.setStyleSheet(
            "padding:5px 8px;background:#252526;border:1px solid #454545;"
        )
        layout.addWidget(self.journal_status)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.journal_table = QTableWidget(0, 8)
        self.journal_table.setHorizontalHeaderLabels(
            (
                "Дата", "Блок", "Скважина", "ПР/ВР",
                "Обозначение", "Вид РВР", "Комментарий", "Статус суток",
            )
        )
        self.journal_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.journal_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.journal_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.journal_table.verticalHeader().hide()
        self.journal_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.journal_table.horizontalHeader().setStretchLastSection(True)
        self.journal_table.itemSelectionChanged.connect(self.refresh_effectiveness)
        splitter.addWidget(self.journal_table)
        analysis = QWidget()
        analysis_layout = QVBoxLayout(analysis)
        self.effectiveness_title = QLabel(
            "Выберите запись в журнале для анализа эффективности"
        )
        self.effectiveness_title.setStyleSheet("font-weight:650;font-size:13px;")
        analysis_layout.addWidget(self.effectiveness_title)
        analysis_body = QSplitter(Qt.Orientation.Horizontal)
        self.effectiveness_table = QTableWidget(0, 4)
        self.effectiveness_table.setHorizontalHeaderLabels(
            ("Период", "Значение, м³/ч", "Изменение", "Изменение, %")
        )
        self.effectiveness_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.effectiveness_table.verticalHeader().hide()
        self.effectiveness_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.effectiveness_table.horizontalHeader().setStretchLastSection(True)
        self.effectiveness_chart = EffectivenessChart()
        analysis_body.addWidget(self.effectiveness_table)
        analysis_body.addWidget(self.effectiveness_chart)
        analysis_body.setSizes((520, 800))
        analysis_layout.addWidget(analysis_body, 1)
        splitter.addWidget(analysis)
        splitter.setSizes((390, 360))
        layout.addWidget(splitter, 1)
        return page

    def _build_types_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        actions = QHBoxLayout()
        actions.addWidget(QLabel(
            "Использованный вид РВР при удалении архивируется, история сохраняется."
        ))
        actions.addStretch()
        add = QPushButton("Добавить вид")
        add.clicked.connect(self.add_type)
        edit = QPushButton("Редактировать")
        edit.clicked.connect(self.edit_type)
        self.archive_type_button = QPushButton("Удалить / архивировать")
        self.archive_type_button.clicked.connect(self.archive_type)
        restore = QPushButton("Восстановить")
        restore.clicked.connect(self.restore_type)
        for button in (add, edit, self.archive_type_button, restore):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.types_table = QTableWidget(0, 5)
        self.types_table.setHorizontalHeaderLabels(
            ("Обозначение", "Наименование", "Цвет", "Активен", "ID")
        )
        self.types_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.types_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.types_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.types_table.verticalHeader().hide()
        self.types_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.types_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.types_table.setColumnHidden(4, True)
        layout.addWidget(self.types_table, 1)
        return page

    def selected_input_day(self) -> str:
        return self.input_day.date().toString("yyyy-MM-dd")

    def reload_all(self) -> None:
        self._reload_filters()
        self.refresh_input()
        self._journal_filters_changed()
        self.refresh_types()

    def _reload_filters(self) -> None:
        selected_type = self.journal_type.currentData()
        selected_block = self.journal_block.currentData()
        self.journal_type.blockSignals(True)
        self.journal_type.clear()
        self.journal_type.addItem("Все виды", None)
        for item in self.service.list_types():
            self.journal_type.addItem(item["short_code"], item["id"])
        _set_combo_data(self.journal_type, selected_type)
        self.journal_type.blockSignals(False)
        self.journal_block.blockSignals(True)
        self.journal_block.clear()
        self.journal_block.addItem("Все блоки", None)
        for block in self.service.list_blocks():
            self.journal_block.addItem(block["block_no"], block["id"])
        _set_combo_data(self.journal_block, selected_block)
        self.journal_block.blockSignals(False)
        self._reload_journal_wells()
        values = self.service.structure_filters()
        for combo, placeholder, rows in (
            (self.journal_flank, "Все фланги", values["flanks"]),
            (self.journal_warehouse, "Все ССК", values["warehouses"]),
            (self.journal_cell, "Все ячейки", values["cells"]),
            (self.journal_site, "Все участки", values["sites"]),
        ):
            selected = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(placeholder, None)
            for row in rows:
                combo.addItem(row["name"], row["id"])
            _set_combo_data(combo, selected)
            combo.blockSignals(False)

    def _journal_block_changed(self) -> None:
        self._reload_journal_wells()
        self._journal_filters_changed()

    def _reload_journal_wells(self) -> None:
        selected = self.journal_well.currentData()
        block_id = self.journal_block.currentData()
        self.journal_well.blockSignals(True)
        self.journal_well.clear()
        if block_id is None:
            self.journal_well.addItem("Сначала выберите блок", None)
            self.journal_well.setEnabled(False)
        else:
            self.journal_well.setEnabled(True)
            self.journal_well.addItem("Все скважины", None)
            for well in self.service.list_wells(block_id):
                self.journal_well.addItem(
                    f"{well['well_type']} — {well['well_no']}", well["id"]
                )
            _set_combo_data(self.journal_well, selected)
        self.journal_well.blockSignals(False)

    def add_input_row(self) -> None:
        if self.service.day_is_approved(self.selected_input_day()):
            QMessageBox.warning(self, "Сутки закрыты", "РВР доступны только для просмотра")
            return
        self._append_input_row(None)

    def _append_input_row(self, event: dict | None) -> None:
        row = self.input_table.rowCount()
        self.input_table.insertRow(row)
        self._input_event_ids.append(event["id"] if event else None)
        block = QComboBox()
        block.addItem("Выберите блок", None)
        for item in self.service.list_blocks():
            block.addItem(item["block_no"], item["id"])
        well = QComboBox()
        kind = QComboBox()
        kind.addItem("Выберите вид РВР", None)
        types = (
            self.service.list_types()
            if event
            else self.service.list_types(active_only=True)
        )
        for item in types:
            kind.addItem(
                f"{item['short_code']} — {item['name']}", item["id"]
            )
        note = QLineEdit(event.get("note") or "" if event else "")
        status = QTableWidgetItem("Сохранено" if event else "Заполните строку")
        status.setFlags(status.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.input_table.setCellWidget(row, 0, block)
        self.input_table.setCellWidget(row, 1, well)
        self.input_table.setCellWidget(row, 2, kind)
        self.input_table.setCellWidget(row, 3, note)
        self.input_table.setItem(row, 4, status)
        if event:
            _set_combo_data(block, event["block_id"])
        self._populate_input_wells(row, event["well_id"] if event else None)
        if event:
            _set_combo_data(kind, event["rvr_type_id"])
        block.currentIndexChanged.connect(
            lambda _index, target=row: self._input_block_changed(target)
        )
        well.currentIndexChanged.connect(
            lambda _index, target=row: self._save_input_row(target)
        )
        kind.currentIndexChanged.connect(
            lambda _index, target=row: self._save_input_row(target)
        )
        note.editingFinished.connect(lambda target=row: self._save_input_row(target))

    def _populate_input_wells(self, row: int, selected=None) -> None:
        block = self.input_table.cellWidget(row, 0)
        well = self.input_table.cellWidget(row, 1)
        well.blockSignals(True)
        well.clear()
        well.addItem("Выберите скважину", None)
        if block.currentData() is not None:
            for item in self.service.list_wells(block.currentData()):
                well.addItem(
                    f"{item['well_type']} — {item['well_no']}", item["id"]
                )
        _set_combo_data(well, selected)
        well.blockSignals(False)

    def _input_block_changed(self, row: int) -> None:
        if self._input_loading:
            return
        self._populate_input_wells(row)
        self.input_table.item(row, 4).setText("Выберите скважину")

    def _save_input_row(self, row: int) -> None:
        if self._input_loading or row >= len(self._input_event_ids):
            return
        block = self.input_table.cellWidget(row, 0)
        well = self.input_table.cellWidget(row, 1)
        kind = self.input_table.cellWidget(row, 2)
        note = self.input_table.cellWidget(row, 3)
        if (
            block.currentData() is None
            or well.currentData() is None
            or kind.currentData() is None
        ):
            self.input_table.item(row, 4).setText("Заполните строку")
            return
        try:
            event_id = self._input_event_ids[row]
            if event_id is None:
                event_id = self.service.add_event(
                    self.selected_input_day(),
                    int(well.currentData()),
                    int(kind.currentData()),
                    note.text(),
                )
                self._input_event_ids[row] = event_id
            else:
                self.service.update_event(
                    event_id,
                    self.selected_input_day(),
                    int(well.currentData()),
                    int(kind.currentData()),
                    note.text(),
                )
            self.input_table.item(row, 4).setText("Сохранено")
            self.data_changed.emit()
            self.refresh_journal()
            self.refresh_types()
        except Exception as exc:
            self.input_table.item(row, 4).setText("Ошибка")
            QMessageBox.warning(self, "Не удалось сохранить РВР", str(exc))

    def refresh_input(self) -> None:
        if not hasattr(self, "input_table"):
            return
        self._input_loading = True
        self.input_table.setRowCount(0)
        self._input_event_ids.clear()
        rows = self.service.events(
            date_from=self.selected_input_day(),
            date_to=self.selected_input_day(),
        )
        for event in rows:
            self._append_input_row(event)
        approved = self.service.day_is_approved(self.selected_input_day())
        self.input_status.setText(
            "Сутки закрыты — только просмотр" if approved else "Черновик, автосохранение"
        )
        for row in range(self.input_table.rowCount()):
            for column in range(4):
                widget = self.input_table.cellWidget(row, column)
                if widget:
                    widget.setEnabled(not approved)
        self.delete_input_button.setEnabled(not approved)
        self._input_loading = False

    def delete_input_row(self) -> None:
        row = self.input_table.currentRow()
        if row < 0:
            return
        event_id = self._input_event_ids[row]
        try:
            if event_id is not None:
                self.service.delete_event(event_id)
            self.data_changed.emit()
            self.refresh_input()
            self.refresh_journal()
            self.refresh_types()
        except Exception as exc:
            QMessageBox.warning(self, "Удаление РВР", str(exc))

    def _journal_filter_values(self) -> tuple:
        return (
            self.journal_from.date().toString("yyyy-MM-dd"),
            self.journal_to.date().toString("yyyy-MM-dd"),
            self.journal_type.currentData(),
            self.journal_block.currentData(),
            self.journal_well.currentData(),
            self.journal_flank.currentData(),
            self.journal_warehouse.currentData(),
            self.journal_cell.currentData(),
            self.journal_site.currentData(),
        )

    def _journal_filters_changed(self, *_args) -> None:
        if not hasattr(self, "journal_table"):
            return
        self._journal_loaded = False
        self._journal_rows = []
        self.journal_table.setRowCount(0)
        self.effectiveness_table.setRowCount(0)
        self.effectiveness_chart.set_analysis(None)
        self.effectiveness_title.setText(
            "Выберите запись в журнале для анализа эффективности"
        )
        self.journal_status.setText(
            "Записи не загружены. Выберите период и нажмите «Прочитать записи»."
        )

    def _period_days(self) -> int:
        start = self.journal_from.date().toPyDate()
        end = self.journal_to.date().toPyDate()
        if end < start:
            raise ValueError("Дата окончания периода меньше даты начала")
        return (end - start).days + 1

    def load_journal(self) -> None:
        try:
            days = self._period_days()
        except ValueError as exc:
            QMessageBox.warning(self, "Период журнала", str(exc))
            return
        if days > 31 and QMessageBox.warning(
            self,
            "Большой период",
            f"Выбран период {days} дней. Загрузка большого журнала может "
            "занять много времени.\n\nПродолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        self._journal_loaded = True
        self.refresh_journal()

    def _read_filtered_events(self) -> list[dict]:
        return self.service.events(*self._journal_filter_values())

    def refresh_journal(self) -> None:
        if not hasattr(self, "journal_table"):
            return
        if not self._journal_loaded:
            return
        self.journal_status.setText("Чтение журнала...")
        self._journal_rows = self._read_filtered_events()
        self.journal_table.setRowCount(len(self._journal_rows))
        for row_index, row in enumerate(self._journal_rows):
            values = (
                row["date"], row["block_no"], row["well_no"], row["well_type"],
                row["short_code"], row["type_name"], row.get("note") or "",
                "Закрыты" if row["day_status"] == "approved" else "Черновик",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column in (4, 5):
                    color = QColor(row["color"])
                    item.setBackground(color)
                    item.setForeground(
                        QColor("#111111") if color.lightness() > 150 else QColor("#FFFFFF")
                    )
                self.journal_table.setItem(row_index, column, item)
        self.effectiveness_table.setRowCount(0)
        self.effectiveness_chart.set_analysis(None)
        self.journal_status.setText(
            f"Загружено записей: {len(self._journal_rows)}"
            if self._journal_rows
            else "За выбранный период записи РВР не найдены"
        )

    def export_journal(self) -> None:
        try:
            self._period_days()
        except ValueError as exc:
            QMessageBox.warning(self, "Период журнала", str(exc))
            return
        start, end = self._journal_filter_values()[:2]
        default_name = f"Журнал_РВР_{start}_{end}.xlsx"
        path, _selected_filter = QFileDialog.getSaveFileName(
            self, "Экспорт журнала РВР", default_name, "Excel (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill

            rows = self._read_filtered_events()
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Журнал РВР"
            headers = (
                "Дата", "Блок", "Скважина", "ПР/ВР", "Обозначение",
                "Вид РВР", "Комментарий", "Статус суток",
            )
            sheet.append(headers)
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="2D2D30")
                cell.alignment = Alignment(horizontal="center")
            for row in rows:
                sheet.append(
                    (
                        row["date"], row["block_no"], row["well_no"],
                        row["well_type"], row["short_code"], row["type_name"],
                        row.get("note") or "",
                        "Закрыты" if row["day_status"] == "approved" else "Черновик",
                    )
                )
                excel_row = sheet.max_row
                color = str(row["color"] or "#607D8B").replace("#", "")
                for column in (5, 6):
                    sheet.cell(excel_row, column).fill = PatternFill(
                        "solid", fgColor=color
                    )
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for column, width in {
                "A": 13, "B": 16, "C": 16, "D": 9, "E": 14,
                "F": 35, "G": 45, "H": 15,
            }.items():
                sheet.column_dimensions[column].width = width
            workbook.save(path)
            QMessageBox.information(
                self,
                "Экспорт завершён",
                f"В файл записано строк: {len(rows)}\n{path}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

    def selected_journal_row(self) -> dict | None:
        row = self.journal_table.currentRow()
        return self._journal_rows[row] if 0 <= row < len(self._journal_rows) else None

    def edit_journal_event(self) -> None:
        row = self.selected_journal_row()
        if not row:
            return
        if row["day_status"] == "approved":
            QMessageBox.warning(self, "Сутки закрыты", "Запись доступна только для просмотра")
            return
        dialog = RvrEventDialog(self.service, row, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.update_event(row["id"], *dialog.values())
            self.data_changed.emit()
            self.refresh_input()
            self.refresh_journal()
            self.refresh_types()
        except Exception as exc:
            QMessageBox.warning(self, "Редактирование РВР", str(exc))

    def delete_journal_event(self) -> None:
        row = self.selected_journal_row()
        if not row:
            return
        if QMessageBox.question(
            self, "Удаление РВР", "Удалить выбранную запись?"
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.delete_event(row["id"])
            self.data_changed.emit()
            self.refresh_input()
            self.refresh_journal()
            self.refresh_types()
        except Exception as exc:
            QMessageBox.warning(self, "Удаление РВР", str(exc))

    def refresh_effectiveness(self) -> None:
        row = self.selected_journal_row()
        if not row:
            return
        analysis = self.service.effectiveness(row["id"])
        event = analysis["event"]
        self.effectiveness_title.setText(
            f"{event['short_code']} — {event['type_name']}  |  "
            f"{event['block_no']} / {event['well_no']}  |  {event['date']}  |  "
            f"Показатель: {analysis['metric_name']}"
        )
        comparison = analysis["comparison"]
        self.effectiveness_table.setRowCount(len(comparison))
        for row_index, item in enumerate(comparison):
            values = (
                item["period"],
                "—" if item["value"] is None else f"{item['value']:.2f}",
                "—" if item["delta"] is None else f"{item['delta']:+.2f}",
                "—" if item["delta_pct"] is None else f"{item['delta_pct']:+.1f}%",
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column in (2, 3) and item["delta"] is not None:
                    cell.setForeground(
                        QColor("#55C878") if item["delta"] >= 0 else QColor("#FF6B6B")
                    )
                self.effectiveness_table.setItem(row_index, column, cell)
        self.effectiveness_chart.set_analysis(analysis)

    def refresh_types(self) -> None:
        self._type_rows = self.service.list_types()
        self.types_table.setRowCount(len(self._type_rows))
        for row_index, row in enumerate(self._type_rows):
            values = (
                row["short_code"], row["name"], "",
                "Да" if row["is_active"] else "Нет", row["id"],
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if not row["is_active"]:
                    item.setForeground(QColor("#888888"))
                self.types_table.setItem(row_index, column, item)
            color = QColor(row["default_color"])
            swatch = QLabel()
            swatch.setMinimumSize(58, 18)
            swatch.setToolTip(f"Цвет вида РВР: {row['default_color']}")
            swatch.setStyleSheet(
                f"background:{color.name()};border:1px solid #8A8A8A;"
                "border-radius:3px;margin:3px 12px;"
            )
            self.types_table.setCellWidget(row_index, 2, swatch)

    def selected_type(self) -> dict | None:
        row = self.types_table.currentRow()
        return self._type_rows[row] if 0 <= row < len(self._type_rows) else None

    def add_type(self) -> None:
        dialog = RvrTypeDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_type(*dialog.values())
            self.data_changed.emit()
            self.reload_all()
        except Exception as exc:
            QMessageBox.warning(self, "Вид РВР", str(exc))

    def edit_type(self) -> None:
        row = self.selected_type()
        if not row:
            return
        dialog = RvrTypeDialog(row, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.save_type(*dialog.values(), type_id=row["id"])
            self.data_changed.emit()
            self.reload_all()
        except Exception as exc:
            QMessageBox.warning(self, "Вид РВР", str(exc))

    def archive_type(self) -> None:
        row = self.selected_type()
        if not row:
            return
        if QMessageBox.question(
            self,
            "Удаление вида РВР",
            "Удалить вид? Если он уже использовался, он будет архивирован.",
        ) != QMessageBox.StandardButton.Yes:
            return
        self.service.archive_or_delete_type(row["id"])
        self.data_changed.emit()
        self.reload_all()

    def restore_type(self) -> None:
        row = self.selected_type()
        if not row:
            return
        self.service.restore_type(row["id"])
        self.data_changed.emit()
        self.reload_all()
