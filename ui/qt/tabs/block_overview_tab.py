from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QTabWidget, QTableWidget, QTableWidgetItem, QGridLayout, QVBoxLayout, QWidget,
)

from core.services.block_overview import BlockOverviewService
from core.services.rvr import RvrService
from ui.qt.dialogs.well_order_dialog import edit_well_order
from ui.qt.dialogs.block_overview_settings_dialog import BlockOverviewSettingsDialog


HEADER_COLOR_ROLE = int(Qt.ItemDataRole.UserRole) + 1
RVR_COLORS_ROLE = int(Qt.ItemDataRole.UserRole) + 2


class VerticalValueDelegate(QStyledItemDelegate):
    def paint(self, painter: QPainter, option, index):
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        text = styled.text
        styled.text = ""
        painter.save()
        painter.fillRect(
            styled.rect,
            QColor(index.data(HEADER_COLOR_ROLE) or "#2D2D30"),
        )
        painter.setFont(index.data(Qt.ItemDataRole.FontRole) or QFont("Segoe UI", 8))
        painter.setPen(styled.palette.text().color())
        if index.data(Qt.ItemDataRole.UserRole) == "vertical":
            center = styled.rect.center()
            painter.translate(center)
            painter.rotate(-90)
            rect = QRectF(-styled.rect.height() / 2, -styled.rect.width() / 2,
                          styled.rect.height(), styled.rect.width())
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        else:
            rect = QRectF(styled.rect).adjusted(5, 0, -4, 0)
            painter.drawText(rect, styled.displayAlignment, text)
        painter.restore()


class RvrValueDelegate(QStyledItemDelegate):
    """Рисует цвет РВР поверх табличной темы, не скрывая число."""

    def paint(self, painter: QPainter, option, index):
        colors = index.data(RVR_COLORS_ROLE) or []
        if not colors:
            super().paint(painter, option, index)
            return
        painter.save()
        segment_width = option.rect.width() / len(colors)
        for position, color_text in enumerate(colors):
            left = option.rect.left() + position * segment_width
            rect = QRectF(
                left, option.rect.top(), segment_width + 0.5, option.rect.height()
            )
            painter.fillRect(rect, QColor(color_text))
        painter.setFont(index.data(Qt.ItemDataRole.FontRole) or option.font)
        average_lightness = sum(QColor(color).lightness() for color in colors) / len(colors)
        painter.setPen(QColor("#111111") if average_lightness > 150 else QColor("#FFFFFF"))
        painter.drawText(
            option.rect.adjusted(2, 0, -2, 0),
            Qt.AlignmentFlag.AlignCenter,
            str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
        )
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(QPen(QColor("#FFFFFF"), 2))
            painter.drawRect(option.rect.adjusted(1, 1, -2, -2))
        painter.restore()


class WellHistoryGrid(QWidget):
    """Матрица «скважины по столбцам, даты по строкам» с закреплённой шапкой."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(0)
        layout.setVerticalSpacing(0)
        self.fixed_header = self._table()
        self.header_table = self._table()
        self.fixed_body = self._table()
        self.body_table = self._table()
        self.fixed_header.setColumnCount(1)
        self.fixed_body.setColumnCount(1)
        self.fixed_header.setRowCount(5)
        self.header_table.setRowCount(5)
        fixed_width = 182
        self.fixed_header.setFixedWidth(fixed_width)
        self.fixed_body.setFixedWidth(fixed_width)
        self.fixed_header.setColumnWidth(0, fixed_width - 2)
        self.fixed_body.setColumnWidth(0, fixed_width - 2)
        self.fixed_header.setItemDelegate(VerticalValueDelegate(self.fixed_header))
        self.header_table.setItemDelegate(VerticalValueDelegate(self.header_table))
        self.body_table.setItemDelegate(RvrValueDelegate(self.body_table))
        for table in (self.fixed_header, self.header_table):
            table.setFixedHeight(5 * 48 + 3)
            table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.fixed_body.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.fixed_body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.header_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.header_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.body_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        for table in (self.header_table, self.body_table):
            table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        for table in (self.fixed_body, self.body_table):
            table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.body_table.horizontalScrollBar().valueChanged.connect(
            self.header_table.horizontalScrollBar().setValue
        )
        self.body_table.verticalScrollBar().valueChanged.connect(
            self.fixed_body.verticalScrollBar().setValue
        )
        self.header_table.horizontalHeader().sectionResized.connect(self._header_resized)
        self.body_table.horizontalHeader().sectionResized.connect(self._body_resized)
        layout.addWidget(self.fixed_header, 0, 0)
        layout.addWidget(self.header_table, 0, 1)
        layout.addWidget(self.fixed_body, 1, 0)
        layout.addWidget(self.body_table, 1, 1)
        layout.setRowStretch(1, 1)
        layout.setColumnStretch(1, 1)

    @staticmethod
    def _table():
        table = QTableWidget()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setAlternatingRowColors(True)
        table.verticalHeader().hide()
        table.horizontalHeader().hide()
        table.setShowGrid(True)
        return table

    def _header_resized(self, column, _old, size):
        if self.body_table.columnWidth(column) != size:
            self.body_table.setColumnWidth(column, size)

    def _body_resized(self, column, _old, size):
        if self.header_table.columnWidth(column) != size:
            self.header_table.setColumnWidth(column, size)

    def set_data(
        self, row_keys, labels, wells, metric_rows, matrix, number_formatter, settings,
        cell_events=None,
    ):
        cell_events = cell_events or {}
        source = {
            key: {"label": label, "values": values}
            for key, label, values in zip(row_keys, labels, metric_rows)
        }
        visible_rows = [
            row for row in sorted(settings["rows"], key=lambda item: item["sort_order"])
            if row["visible"] and row["row_key"] in source
        ]
        well_columns = len(wells)
        self.header_table.setColumnCount(well_columns)
        self.body_table.setColumnCount(well_columns)
        self.fixed_header.setRowCount(len(visible_rows))
        self.header_table.setRowCount(len(visible_rows))
        row_heights = [52 if row["orientation"] == "vertical" else 29 for row in visible_rows]
        height = sum(row_heights) + 3
        self.fixed_header.setFixedHeight(height)
        self.header_table.setFixedHeight(height)
        for row_index, row_setting in enumerate(visible_rows):
            source_row = source[row_setting["row_key"]]
            color = QColor(row_setting["color"])
            item = QTableWidgetItem(source_row["label"])
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            font = QFont("Segoe UI", row_setting["font_size"]); font.setBold(True)
            item.setFont(font); item.setBackground(color)
            item.setData(Qt.ItemDataRole.UserRole, "horizontal")
            item.setData(HEADER_COLOR_ROLE, row_setting["color"])
            self.fixed_header.setItem(row_index, 0, item)
            self.fixed_header.setRowHeight(row_index, row_heights[row_index])
            self.header_table.setRowHeight(row_index, row_heights[row_index])
        for column, well in enumerate(wells):
            for row_index, row_setting in enumerate(visible_rows):
                source_row = source[row_setting["row_key"]]
                value = source_row["values"].get(int(well["id"]))
                text = (
                    well["well_no"] if row_setting["row_key"] == "well"
                    else number_formatter(value, 1)
                )
                item = QTableWidgetItem(str(text))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                font = QFont("Segoe UI", row_setting["font_size"])
                if row_setting["row_key"] == "well": font.setBold(True)
                item.setFont(font)
                item.setBackground(QColor(row_setting["color"]))
                item.setData(Qt.ItemDataRole.UserRole, row_setting["orientation"])
                item.setData(HEADER_COLOR_ROLE, row_setting["color"])
                self.header_table.setItem(row_index, column, item)
            width = settings["column_width"]
            self.header_table.setColumnWidth(column, width)
            self.body_table.setColumnWidth(column, width)
        self.body_table.setRowCount(len(matrix))
        self.fixed_body.setRowCount(len(matrix))
        data_font_size = int(settings.get("data_font_size", 9))
        data_font = QFont("Segoe UI", data_font_size)
        self.fixed_body.setFont(data_font)
        self.body_table.setFont(data_font)
        data_row_height = max(25, data_font_size + 16)
        for row, values in enumerate(matrix):
            date_item = QTableWidgetItem(str(values[0]))
            date_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            date_item.setFont(data_font)
            self.fixed_body.setItem(row, 0, date_item)
            self.fixed_body.setRowHeight(row, data_row_height)
            self.body_table.setRowHeight(row, data_row_height)
            for column, value in enumerate(values[1:]):
                item = QTableWidgetItem(number_formatter(value, 1))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setFont(data_font)
                events = cell_events.get(
                    (str(values[0]), int(wells[column]["id"])), []
                )
                if events:
                    item.setData(
                        RVR_COLORS_ROLE, [event["color"] for event in events]
                    )
                    item.setToolTip(
                        "\n".join(
                            f"{event['short_code']} — {event['type_name']}"
                            + (f": {event['note']}" if event.get("note") else "")
                            for event in events
                        )
                    )
                self.body_table.setItem(row, column, item)


class BlockOverviewTab(QWidget):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = BlockOverviewService(db)
        self.rvr_service = RvrService(db)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 7, 8, 8)
        controls = QHBoxLayout()
        title = QLabel("Обзор блока за всё время")
        title.setStyleSheet("font-size:18px;font-weight:700;")
        controls.addWidget(title)
        controls.addSpacing(20)
        controls.addWidget(QLabel("Блок:"))
        self.block_combo = QComboBox()
        self.block_combo.setMinimumWidth(220)
        self.block_combo.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.block_combo)
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.reload_structure)
        controls.addWidget(refresh)
        controls.addStretch()
        controls.addWidget(QLabel("Общая пористость:"))
        self.porosity = QDoubleSpinBox()
        self.porosity.setRange(0.001, 0.999)
        self.porosity.setDecimals(3)
        self.porosity.setSingleStep(0.01)
        self.porosity.setValue(self.service.get_porosity())
        controls.addWidget(self.porosity)
        save_porosity = QPushButton("Сохранить пористость")
        save_porosity.clicked.connect(self._save_porosity)
        controls.addWidget(save_porosity)
        root.addLayout(controls)

        self.block_info = QLabel()
        self.block_info.setStyleSheet(
            "padding:6px;background:#252526;border:1px solid #454545;font-weight:600;"
        )
        root.addWidget(self.block_info)
        self.kpi = QLabel()
        self.kpi.setWordWrap(True)
        self.kpi.setStyleSheet(
            "padding:9px;background:#20303b;border:1px solid #3a6b86;font-size:13px;"
        )
        root.addWidget(self.kpi)

        self.tabs = QTabWidget()
        self.pr_grid = WellHistoryGrid()
        self.vr_grid = WellHistoryGrid()
        self.pr_table = self.pr_grid.header_table
        self.vr_table = self.vr_grid.header_table
        self.pr_history = self.pr_grid.body_table
        self.vr_history = self.vr_grid.body_table
        self.tabs.addTab(self._table_page(self.pr_grid, "overview_pr", "PR"), "Скважины ПР")
        self.tabs.addTab(self._table_page(self.vr_grid, "overview_vr", "VR"), "Скважины ВР")

        daily_page = QWidget()
        daily_layout = QVBoxLayout(daily_page)
        self.daily_table = self._make_table((
            "Дата", "Откачано ПР, м³", "Подано ВР, м³",
            "Средний ПР, м³/ч", "Средняя ВР, м³/ч", "Кислота, т",
        ))
        daily_layout.addWidget(self.daily_table)
        self.tabs.addTab(daily_page, "Итоги блока по суткам")
        root.addWidget(self.tabs, 1)
        self.reload_structure()

    @staticmethod
    def _make_table(headers) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setMinimumSectionSize(90)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        return table

    def _table_page(self, table, context: str, well_type: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        row.addStretch()
        button = QPushButton("Настроить порядок скважин")
        button.clicked.connect(
            lambda: self._edit_order(context, well_type)
        )
        row.addWidget(button)
        view_button = QPushButton("Настроить вид заголовка")
        view_button.clicked.connect(lambda: self._edit_view(well_type))
        row.addWidget(view_button)
        layout.addLayout(row)
        layout.addWidget(table)
        return page

    def block_id(self):
        value = self.block_combo.currentData()
        return int(value) if value is not None else None

    def reload_structure(self):
        selected = self.block_combo.currentData()
        self.block_combo.blockSignals(True)
        self.block_combo.clear()
        for row in self.service.list_blocks():
            self.block_combo.addItem(row["block_no"], row["id"])
        index = self.block_combo.findData(selected)
        if index >= 0:
            self.block_combo.setCurrentIndex(index)
        self.block_combo.blockSignals(False)
        self.refresh()

    def refresh(self):
        block_id = self.block_id()
        if block_id is None:
            return
        info = self.service.block_info(block_id)
        self.block_info.setText(
            f"{info.get('block_no','')}  |  Фланг: {info.get('flank') or '—'}  |  "
            f"ССК: {info.get('warehouse') or '—'}  |  Ячейка: {info.get('cell') or '—'}  |  "
            f"Участок: {info.get('site') or '—'}"
        )
        pr = self.service.pr_summary(block_id)
        vr = self.service.vr_summary(block_id)
        totals = self.service.totals(block_id)
        period = (
            f"{totals['first_date']} — {totals['last_date']}"
            if totals["first_date"] else "нет данных"
        )
        self.kpi.setText(
            f"Период: {period}    |    ПР: {totals['pr_count']} скв., "
            f"откачано {totals['pr_m3']:,.1f} м³    |    ВР: {totals['vr_count']} скв., "
            f"подано {totals['vr_m3']:,.1f} м³    |    "
            f"Расчётная добыча металла: {totals['metal_kg']:,.1f} кг    |    "
            f"Расчётно подано кислоты: {totals['acid_t']:,.3f} т"
        )
        self._fill_well_grids(block_id, pr, vr)

    @staticmethod
    def _number(value, decimals=1):
        return "—" if value is None else f"{float(value):,.{decimals}f}"

    def _fill_well_grids(self, block_id, pr_rows, vr_rows):
        rvr_cells = self.rvr_service.cell_events(block_id)
        pr_wells, _dates, pr_matrix = self.service.history_matrix(block_id, "PR")
        pr_by_id = {int(row["id"]): row for row in pr_rows}
        self.pr_grid.set_data(
            ("kg_day", "kg_h", "metal", "regulation", "well"),
            ("Добыча за последние сутки, кг", "Добыча, кг/ч", "Содержание, мг/л", "Регламент ПР, м³/ч", "Скважина ПР"),
            pr_wells,
            [
                {well_id: row.get("kg_day") for well_id, row in pr_by_id.items()},
                {well_id: row.get("kg_h") for well_id, row in pr_by_id.items()},
                {well_id: row.get("metal") for well_id, row in pr_by_id.items()},
                {well_id: row.get("regulation") for well_id, row in pr_by_id.items()},
                {well_id: row.get("well_no") for well_id, row in pr_by_id.items()},
            ],
            pr_matrix,
            self._number,
            self.service.grid_settings("PR"),
            rvr_cells,
        )
        vr_wells, _dates, vr_matrix = self.service.history_matrix(block_id, "VR")
        vr_by_id = {int(row["id"]): row for row in vr_rows}
        self.vr_grid.set_data(
            ("radius", "acid", "solution", "regulation", "well"),
            ("Радиус растекания, м", "Подано кислоты расчётно, т", "Подано раствора всего, м³", "Регламент ВР, м³/ч", "Скважина ВР"),
            vr_wells,
            [
                {well_id: row.get("radius_m") for well_id, row in vr_by_id.items()},
                {well_id: row.get("acid_t") for well_id, row in vr_by_id.items()},
                {well_id: row.get("total_volume") for well_id, row in vr_by_id.items()},
                {well_id: row.get("regulation") for well_id, row in vr_by_id.items()},
                {well_id: row.get("well_no") for well_id, row in vr_by_id.items()},
            ],
            vr_matrix,
            self._number,
            self.service.grid_settings("VR"),
            rvr_cells,
        )
        daily = self.service.daily_totals(block_id)
        self.daily_table.setRowCount(len(daily))
        for r, row in enumerate(daily):
            values = (row["date"], row["pr_m3"], row["vr_m3"], row["pr_rate"], row["vr_rate"], row["acid_t"])
            for c, value in enumerate(values):
                self.daily_table.setItem(r, c, QTableWidgetItem(
                    str(value) if c == 0 else self._number(value, 3 if c == 5 else 1)
                ))

    def _save_porosity(self):
        self.service.set_porosity(self.porosity.value())
        self.refresh()

    def _edit_order(self, context, well_type):
        if edit_well_order(self, self.db, self.block_id(), context, well_type):
            self.refresh()

    def _edit_view(self, context):
        dialog = BlockOverviewSettingsDialog(self.service, context, self)
        if dialog.exec():
            self.refresh()
