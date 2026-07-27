from __future__ import annotations

from datetime import date, timedelta

from PyQt6.QtCore import QDate, QEvent, QSettings, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.services.dashboard import DashboardService
from core.services.daily_workflow import DailyWorkflowService
from core.services.regulations import RegulationService
from core.services.rvr import RvrService


class NumericItem(QTableWidgetItem):
    def __init__(self, value: float | None, decimals: int = 3):
        text = "" if value is None else f"{float(value):.{decimals}f}"
        super().__init__(text)
        self.setData(Qt.ItemDataRole.UserRole, value)
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other):
        left = self.data(Qt.ItemDataRole.UserRole)
        right = other.data(Qt.ItemDataRole.UserRole)
        if left is None:
            return right is not None
        if right is None:
            return False
        return float(left) < float(right)


class MainDashboard(QWidget):
    """Главный экран: оперативная сводка текущих отчётных суток."""

    open_block_requested = pyqtSignal(int, str)
    open_warehouse_requested = pyqtSignal(object, str)

    BLOCK_COLUMNS = (
        ("Блок", "block_no"),
        ("Фланг", "flank"),
        ("Склад H₂SO₄", "warehouse"),
        ("Ячейка ВЛ", "cell"),
        ("Участок", "site"),
        ("ВР, м³/ч", "hourly_injectivity"),
        ("ВР регл., м³/ч", "vr_regulation_m3h"),
        ("ВР, м³/сут", "daily_injectivity"),
        ("ПР, м³/ч", "hourly_debit"),
        ("ПР регл., м³/ч", "pr_regulation_m3h"),
        ("ПР, м³/сут", "daily_debit"),
        ("Металл, мг/л", "metal_mg_l"),
        ("Добыча, кг/ч", "hourly_production_kg"),
        ("Добыча, кг/сут", "daily_production_kg"),
        ("ВР, ч (ср.)", "vr_avg_hours"),
        ("ПР, ч (ср.)", "pr_avg_hours"),
        ("Кислота, т/ч", "hourly_acid_t"),
        ("Кислота, т/сут", "daily_acid_t"),
        ("К-1 регл., г/л", "collector_1_reg"),
        ("К-1 расч., г/л", "collector_1_calc"),
        ("К-2 регл., г/л", "collector_2_reg"),
        ("К-2 расч., г/л", "collector_2_calc"),
    )
    SUMMARY_COLUMNS = (
        ("Наименование", "name"),
        ("ВР, м³/ч", "hourly_injectivity"),
        ("ВР, м³/сут", "daily_injectivity"),
        ("ПР, м³/ч", "hourly_debit"),
        ("ПР, м³/сут", "daily_debit"),
        ("Металл, мг/л", "metal_mg_l"),
        ("Добыча, кг/ч", "hourly_production_kg"),
        ("Добыча, кг/сут", "daily_production_kg"),
        ("Время ВР, ч (ср.)", "vr_avg_hours"),
        ("Время ПР, ч (ср.)", "pr_avg_hours"),
        ("Кислота, т/ч", "hourly_acid_t"),
        ("Кислота, т/сут", "daily_acid_t"),
    )
    WAREHOUSE_COLUMNS = (
        ("Склад серной кислоты", "name"),
        ("Остаток прошлый, т", "previous_balance_t"),
        ("Приход, т", "receipts_t"),
        ("Расход общий, т", "consumption_t"),
        ("ЦППР, т", "cppr_consumption_t"),
        ("На полигон, т", "polygon_consumption_t"),
        ("Qобщ, т", "q_total_consumption_t"),
        ("Δ Qобщ, т", "q_total_delta_t"),
        ("Остаток текущий, т", "current_balance_t"),
        ("Машин", "truck_count"),
    )
    RVR_COLUMNS = (
        ("Обозначение", "short_code"),
        ("Вид РВР", "type_name"),
        ("Скважины", "wells_text"),
        ("Количество", "count"),
    )

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.dashboard_service = DashboardService(db)
        self.workflow_service = DailyWorkflowService(db)
        self.regulation_service = RegulationService(db)
        self.rvr_service = RvrService(db)
        self.settings = QSettings("UchetPoligon", "DailyDashboard")
        if self.settings.value("schema/block_columns") != "daily_regulations_v1":
            self.settings.remove("sort/blocks")
            self.settings.setValue("schema/block_columns", "daily_regulations_v1")
        self._block_rows: list[dict] = []
        self._warehouse_rows: list[dict] = []
        self._sort_state: dict[str, dict] = {}
        self._header_context_tables: dict[object, QTableWidget] = {}
        self._loading_filters = False
        self._build_ui()
        self._load_filters()
        self.set_date(self.dashboard_service.get_open_date())

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.page_scroll = QScrollArea()
        self.page_scroll.setWidgetResizable(True)
        self.page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.page_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(4, 3, 4, 4)
        root.setSpacing(3)
        self.page_scroll.setWidget(page)
        outer.addWidget(self.page_scroll)

        top = QHBoxLayout()
        title = QLabel("Оперативная суточная сводка")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        top.addWidget(title)
        top.addStretch()
        top.addWidget(QLabel("Отчётные сутки:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.dateChanged.connect(self.refresh_data)
        top.addWidget(self.date_edit)
        self.filter_button = QPushButton("Фильтры")
        self.filter_button.clicked.connect(self.toggle_filters)
        top.addWidget(self.filter_button)
        self.tools_button = QPushButton("Настройка таблицы ▾")
        self.tools_button.clicked.connect(self._show_tools_menu)
        top.addWidget(self.tools_button)
        self.archive_button = QPushButton("Закрыть сутки")
        self.archive_button.clicked.connect(self.archive_day)
        top.addWidget(self.archive_button)
        root.addLayout(top)

        self.status_label = QLabel()
        self.status_label.setStyleSheet(
            "padding: 3px 7px; background: #252526; border: 1px solid #454545;"
        )
        root.addWidget(self.status_label)

        self.kpi_label = QLabel()
        self.kpi_label.setStyleSheet(
            "padding: 4px 7px; background: #202A32; color: #E8F2FA; "
            "border: 1px solid #355269; font-weight: 650;"
        )
        root.addWidget(self.kpi_label)

        self.filters_frame = QFrame()
        self.filters_frame.setObjectName("dashboardFilters")
        filters = QHBoxLayout(self.filters_frame)
        filters.setContentsMargins(5, 3, 5, 3)
        filters.setSpacing(5)
        filters.addWidget(QLabel("Фильтры:"))
        self.flank_filter = self._filter_combo("Все фланги")
        self.warehouse_filter = self._filter_combo("Все склады")
        self.cell_filter = self._filter_combo("Все ячейки")
        self.site_filter = self._filter_combo("Все участки")
        for combo in (
            self.flank_filter,
            self.warehouse_filter,
            self.cell_filter,
            self.site_filter,
        ):
            filters.addWidget(combo)
        reset = QPushButton("Сбросить")
        reset.clicked.connect(self.reset_filters)
        filters.addWidget(reset)
        filters.addStretch()
        close_filters = QPushButton("Скрыть")
        close_filters.clicked.connect(self.toggle_filters)
        filters.addWidget(close_filters)
        self.filters_frame.setVisible(False)
        root.addWidget(self.filters_frame)

        self.block_table = self._make_table("blocks", self.BLOCK_COLUMNS)
        self.block_table.cellClicked.connect(self._block_clicked)
        self.summary_table = self._make_table("summary", self.SUMMARY_COLUMNS)
        self.flank_table = self.summary_table
        self.warehouse_table = self._make_table("warehouses", self.WAREHOUSE_COLUMNS)
        self.warehouse_table.cellClicked.connect(self._warehouse_clicked)
        self.rvr_table = self._make_table("rvr", self.RVR_COLUMNS)
        self.rvr_empty_label = QLabel("РВР за прошедшие сутки не проводился")
        self.rvr_empty_label.setStyleSheet(
            "padding:8px;background:#252526;border:1px solid #454545;"
        )
        block_section = self._section("Все блоки", self.block_table)
        summary_section = self._section(
            "Сводка по флангам и полигону", self.summary_table
        )
        warehouse_section = self._section("Склады серной кислоты", self.warehouse_table)
        self.rvr_section = self._section(
            "Ремонтно-восстановительные работы за сутки", self.rvr_table
        )
        root.addWidget(block_section)
        root.addWidget(summary_section)
        root.addWidget(warehouse_section)
        root.addWidget(self.rvr_section)
        root.addWidget(self.rvr_empty_label)
        root.addStretch()

    def toggle_filters(self) -> None:
        self.filters_frame.setVisible(not self.filters_frame.isVisible())

    def _show_tools_menu(self) -> None:
        menu = QMenu(self)
        columns_menu = menu.addMenu("Показать/скрыть столбцы")
        self._populate_column_menu(columns_menu, self.block_table)
        show_all_columns = menu.addAction("Показать все столбцы")
        show_all_columns.triggered.connect(
            lambda: self._show_all_columns(self.block_table)
        )
        menu.addSeparator()
        menu.addAction("Скрыть выбранный блок", self.hide_selected_block)
        hidden_menu = menu.addMenu("Вернуть скрытый блок")
        hidden_blocks = self.dashboard_service.hidden_blocks()
        if hidden_blocks:
            for block in hidden_blocks:
                action = hidden_menu.addAction(block["block_no"])
                action.triggered.connect(
                    lambda _checked=False, block_id=block["id"]: self.show_hidden_block(block_id)
                )
            hidden_menu.addSeparator()
            hidden_menu.addAction("Показать все блоки", self.show_all_blocks)
        else:
            empty = hidden_menu.addAction("Скрытых блоков нет")
            empty.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Настройка порядка строк…", self.edit_block_order)
        menu.exec(self.tools_button.mapToGlobal(self.tools_button.rect().bottomLeft()))

    def edit_block_order(self) -> None:
        from ui.qt.dialogs.block_order_dialog import BlockOrderDialog

        dialog = BlockOrderDialog(self.dashboard_service, self)
        if dialog.exec():
            self._disable_sort(self.block_table)
            self.refresh_data()

    def _filter_combo(self, placeholder: str) -> QComboBox:
        combo = QComboBox()
        combo.setMinimumWidth(150)
        combo.setMaxVisibleItems(30)
        combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        combo.setStyleSheet(
            "QComboBox QAbstractItemView { min-height: 76px; }"
        )
        combo.addItem(placeholder, None)
        combo.currentIndexChanged.connect(self.refresh_data)
        return combo

    def _section(self, title: str, table: QTableWidget) -> QFrame:
        frame = QFrame()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        label = QLabel(title)
        label.setStyleSheet("font-weight: 650; font-size: 11px; padding-left: 3px;")
        layout.addWidget(label)
        layout.addWidget(table)
        return frame

    def _make_table(self, name: str, columns) -> QTableWidget:
        table = QTableWidget(0, len(columns))
        table.setObjectName(f"{name}_table")
        table.setProperty("settings_name", name)
        table.setHorizontalHeaderLabels([column[0] for column in columns])
        table.setSortingEnabled(False)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setWordWrap(False)
        table.setShowGrid(True)
        table.verticalHeader().setDefaultSectionSize(22)
        table.verticalHeader().setVisible(False)
        table.setStyleSheet(
            "QTableWidget { font-size: 9pt; gridline-color: #3A3D41; }"
            "QTableWidget::item { padding: 1px 3px; }"
            "QHeaderView::section { padding: 3px 4px; font-size: 8.5pt; }"
        )
        header = table.horizontalHeader()
        header.setSectionsMovable(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(48)
        header.setFixedHeight(34)
        sort_enabled = str(
            self.settings.value(f"sort/{name}/enabled", "false")
        ).lower() in ("1", "true", "yes")
        sort_column = int(self.settings.value(f"sort/{name}/column", 0))
        sort_order_value = int(
            self.settings.value(
                f"sort/{name}/order", int(Qt.SortOrder.AscendingOrder.value)
            )
        )
        sort_order = Qt.SortOrder(sort_order_value)
        self._sort_state[name] = {
            "enabled": sort_enabled,
            "column": sort_column,
            "order": sort_order,
        }
        header.setSortIndicator(sort_column, sort_order)
        header.setSortIndicatorShown(sort_enabled)
        header.sectionClicked.connect(
            lambda column, target=table: self._sort_table(target, column)
        )
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # На Windows контекстное событие заголовка иногда приходит во viewport,
        # а не в сам QHeaderView. Перехватываем оба объекта явно.
        for target in (header, header.viewport()):
            self._header_context_tables[target] = table
            target.installEventFilter(self)
        saved = self.settings.value(self._header_settings_key(name))
        if saved:
            header.restoreState(saved)
        else:
            widths = {
                "blocks": (90, 66, 78, 105, 82, 82, 88, 82, 82, 88, 78, 88, 76, 86, 94, 72, 72, 76, 84, 74, 74, 74),
                "summary": (105, 82, 92, 78, 88, 76, 86, 94, 72, 72, 76, 84),
                "warehouses": (
                    150, 105, 82, 92, 72, 90, 78, 82, 105, 55
                ),
            }.get(name, ())
            for column, width in enumerate(widths):
                table.setColumnWidth(column, width)
        header.sectionMoved.connect(lambda *_args, target=name, h=header: self._save_header(target, h))
        header.sectionResized.connect(lambda *_args, target=name, h=header: self._save_header(target, h))
        return table

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.ContextMenu:
            table = self._header_context_tables.get(watched)
            if table is not None:
                header = table.horizontalHeader()
                point = header.mapFromGlobal(event.globalPos())
                self._show_column_menu(table, point)
                return True
        return super().eventFilter(watched, event)

    def _sort_table(self, table: QTableWidget, column: int) -> None:
        name = str(table.property("settings_name"))
        state = self._sort_state[name]
        order = Qt.SortOrder.AscendingOrder
        if state["enabled"] and state["column"] == column:
            order = (
                Qt.SortOrder.DescendingOrder
                if state["order"] == Qt.SortOrder.AscendingOrder
                else Qt.SortOrder.AscendingOrder
            )
        state.update(enabled=True, column=column, order=order)
        table.horizontalHeader().setSortIndicator(column, order)
        table.horizontalHeader().setSortIndicatorShown(True)
        table.sortItems(column, order)
        self.settings.setValue(f"sort/{name}/enabled", True)
        self.settings.setValue(f"sort/{name}/column", column)
        self.settings.setValue(f"sort/{name}/order", int(order.value))
        self.settings.sync()

    def _save_header(self, name: str, header: QHeaderView) -> None:
        self.settings.setValue(self._header_settings_key(name), header.saveState())

    @staticmethod
    def _header_settings_key(name: str) -> str:
        version = "v4" if name in ("blocks", "warehouses") else "v2"
        return f"header_compact_{version}/{name}"

    def _show_column_menu(self, table: QTableWidget, point) -> None:
        menu = QMenu(self)
        self._populate_column_menu(menu, table)
        menu.addSeparator()
        menu.addAction("Показать все столбцы", lambda: self._show_all_columns(table))
        menu.exec(table.horizontalHeader().mapToGlobal(point))

    def _populate_column_menu(self, menu: QMenu, table: QTableWidget) -> None:
        for column in range(table.columnCount()):
            action = QAction(table.horizontalHeaderItem(column).text(), menu)
            action.setCheckable(True)
            action.setChecked(not table.isColumnHidden(column))
            action.toggled.connect(
                lambda visible, c=column, target=table: self._set_column_visible(
                    target, c, visible
                )
            )
            menu.addAction(action)

    def _set_column_visible(
        self, table: QTableWidget, column: int, visible: bool
    ) -> None:
        table.setColumnHidden(column, not visible)
        name = str(table.property("settings_name"))
        self._save_header(name, table.horizontalHeader())
        self.settings.sync()
        QTimer.singleShot(0, self._fit_all_tables)

    def _show_all_columns(self, table: QTableWidget) -> None:
        for column in range(table.columnCount()):
            table.setColumnHidden(column, False)
        name = str(table.property("settings_name"))
        self._save_header(name, table.horizontalHeader())
        self.settings.sync()

    def _load_filters(self) -> None:
        self._loading_filters = True
        values = self.dashboard_service.filter_values()
        for combo, options in (
            (self.flank_filter, values["flanks"]),
            (self.warehouse_filter, values["warehouses"]),
            (self.cell_filter, values["cells"]),
            (self.site_filter, values["sites"]),
        ):
            selected = combo.currentData()
            placeholder = combo.itemText(0)
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(placeholder, None)
            for label, value in options:
                combo.addItem(str(label), value)
            selected_index = combo.findData(selected)
            combo.setCurrentIndex(max(selected_index, 0))
            row_height = max(combo.view().sizeHintForRow(0), 24)
            popup_height = row_height * combo.count() + 4
            combo.view().setMinimumHeight(popup_height)
            combo.view().setMaximumHeight(popup_height)
            combo.blockSignals(False)
        self._loading_filters = False

    def reload_structure(self) -> None:
        self._load_filters()
        self.refresh_data()

    def selected_date(self) -> str:
        return self.date_edit.date().toString("yyyy-MM-dd")

    def set_date(self, day: str) -> None:
        parsed = date.fromisoformat(day)
        self.date_edit.setDate(QDate(parsed.year, parsed.month, parsed.day))
        self.refresh_data()

    def reset_filters(self) -> None:
        for combo in (
            self.flank_filter,
            self.warehouse_filter,
            self.cell_filter,
            self.site_filter,
        ):
            combo.setCurrentIndex(0)
        self.refresh_data()

    def refresh_data(self) -> None:
        if self._loading_filters:
            return
        day = self.selected_date()
        self._block_rows = self.dashboard_service.block_summaries(
            day,
            flank=self.flank_filter.currentData(),
            warehouse_id=self.warehouse_filter.currentData(),
            cell=self.cell_filter.currentData(),
            site_id=self.site_filter.currentData(),
        )
        flanks = self.dashboard_service.grouped_summaries(self._block_rows, "flank")
        polygon = self.dashboard_service.polygon_summary(self._block_rows)
        self._warehouse_rows = self.dashboard_service.warehouse_summaries(day)
        active_filters = sum(
            combo.currentData() is not None
            for combo in (
                self.flank_filter,
                self.warehouse_filter,
                self.cell_filter,
                self.site_filter,
            )
        )
        self.filter_button.setText(
            f"Фильтры ({active_filters})" if active_filters else "Фильтры"
        )
        filled_blocks = sum(bool(row.get("_has_data")) for row in self._block_rows)
        receipts = sum(float(row.get("receipts_t") or 0) for row in self._warehouse_rows)
        current_balances = [row.get("current_balance_t") for row in self._warehouse_rows]
        balance = (
            sum(float(value) for value in current_balances)
            if current_balances and all(value is not None for value in current_balances)
            else None
        )
        self.kpi_label.setText(
            f"Блоки: {filled_blocks}/{len(self._block_rows)} заполнено   |   "
            f"ВР: {self._display_number(polygon.get('hourly_injectivity'))} м³/ч   |   "
            f"ПР: {self._display_number(polygon.get('hourly_debit'))} м³/ч   |   "
            f"Добыча: {self._display_number(polygon.get('daily_production_kg'))} кг/сут   |   "
            f"Кислота: {self._display_number(polygon.get('daily_acid_t'))} т/сут   |   "
            f"Приход ССК: {receipts:.1f} т   |   "
            f"Остаток ССК: {self._display_number(balance)} т"
        )
        self._fill_table(self.block_table, self.BLOCK_COLUMNS, self._block_rows)
        self._fill_table(
            self.summary_table, self.SUMMARY_COLUMNS, [*flanks, polygon]
        )
        def complete_total(key: str):
            values = [row.get(key) for row in self._warehouse_rows]
            return (
                sum(float(value) for value in values)
                if values and all(value is not None for value in values)
                else None
            )

        warehouse_total = {
            "warehouse_id": None,
            "name": "ССК общий",
            "previous_balance_t": complete_total("previous_balance_t"),
            "receipts_t": complete_total("receipts_t"),
            "consumption_t": complete_total("consumption_t"),
            "cppr_consumption_t": complete_total("cppr_consumption_t"),
            "polygon_consumption_t": complete_total("polygon_consumption_t"),
            "q_total_consumption_t": complete_total("q_total_consumption_t"),
            "q_total_delta_t": complete_total("q_total_delta_t"),
            "current_balance_t": complete_total("current_balance_t"),
            "truck_count": sum(int(row.get("truck_count") or 0) for row in self._warehouse_rows),
        }
        self._fill_table(
            self.warehouse_table,
            self.WAREHOUSE_COLUMNS,
            [*self._warehouse_rows, warehouse_total],
        )
        rvr_rows = self.rvr_service.daily_summary(day)
        for row in rvr_rows:
            row["wells_text"] = "; ".join(row["wells"])
        self._fill_table(self.rvr_table, self.RVR_COLUMNS, rvr_rows)
        self.rvr_section.setVisible(bool(rvr_rows))
        self.rvr_empty_label.setVisible(not rvr_rows)
        status = self.workflow_service.get_workflow_status(day)
        summary = status.get("summary") or {}
        state = summary.get("status", "не начаты")
        self.status_label.setText(
            f"Сутки: {day}  |  Статус: {state}  |  "
            f"Кислота сверена: {'да' if status['progress']['acid_reconciled'] else 'нет'}"
        )
        self.archive_button.setEnabled(state != "approved")
        QTimer.singleShot(0, self._fit_all_tables)

    @staticmethod
    def _display_number(value) -> str:
        return "—" if value is None else f"{float(value):,.1f}".replace(",", " ")

    def _fill_table(self, table: QTableWidget, columns, rows: list[dict]) -> None:
        table.setSortingEnabled(False)
        table.setRowCount(len(rows))
        text_keys = {
            "block_no", "flank", "warehouse", "cell", "site", "collectors",
            "name", "short_code", "type_name", "wells_text",
        }
        for row_index, row in enumerate(rows):
            for column_index, (_title, key) in enumerate(columns):
                value = row.get(key)
                if key in text_keys:
                    item = QTableWidgetItem("" if value is None else str(value))
                    if key in ("short_code", "type_name") and row.get("color"):
                        color = QColor(row["color"])
                        item.setBackground(color)
                        item.setForeground(
                            QColor("#111111")
                            if color.lightness() > 150
                            else QColor("#FFFFFF")
                        )
                    if key in ("block_no", "name"):
                        item.setForeground(QBrush(QColor("#4FC1FF")))
                        item.setToolTip("Нажмите, чтобы открыть подробные данные")
                else:
                    if key in ("truck_count", "count"):
                        decimals = 0
                    elif key in (
                        "vr_regulation_m3h",
                        "pr_regulation_m3h",
                        "collector_1_reg",
                        "collector_2_reg",
                    ):
                        decimals = 1
                    else:
                        decimals = 3
                    item = NumericItem(value, decimals)
                    if key == "metal_mg_l" and row.get("metal_analysis_date"):
                        item.setToolTip(
                            f"Использованы последние анализы на {row['metal_analysis_date']}"
                        )
                if table is self.block_table and column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole + 1, row["block_id"])
                if table is self.warehouse_table and column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole + 1, row["warehouse_id"])
                if (
                    table in (self.summary_table, self.warehouse_table)
                    and row.get("name") in ("Полигон", "ССК общий")
                ):
                    item.setBackground(QColor("#29445A"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                table.setItem(row_index, column_index, item)
        name = str(table.property("settings_name"))
        state = self._sort_state.get(name, {})
        if state.get("enabled") and state.get("column", -1) < table.columnCount():
            table.sortItems(state["column"], state["order"])
        self._fit_table_height(table)

    def _fit_table_height(self, table: QTableWidget) -> None:
        rows_height = sum(table.rowHeight(row) for row in range(table.rowCount()))
        horizontal_needed = table.horizontalHeader().length() > max(table.viewport().width(), 1)
        scrollbar_height = (
            table.horizontalScrollBar().sizeHint().height() if horizontal_needed else 0
        )
        table.setFixedHeight(
            table.horizontalHeader().height()
            + rows_height
            + scrollbar_height
            + table.frameWidth() * 2
            + 2
        )

    def _fit_all_tables(self) -> None:
        for table in (
            self.block_table,
            self.summary_table,
            self.warehouse_table,
            self.rvr_table,
        ):
            self._fit_table_height(table)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._fit_all_tables)

    def _block_clicked(self, row: int, column: int) -> None:
        if column != 0:
            return
        item = self.block_table.item(row, 0)
        block_id = item.data(Qt.ItemDataRole.UserRole + 1) if item else None
        if block_id is not None:
            self.open_block_requested.emit(int(block_id), self.selected_date())

    def _warehouse_clicked(self, row: int, column: int) -> None:
        if column != 0:
            return
        item = self.warehouse_table.item(row, 0)
        warehouse_id = item.data(Qt.ItemDataRole.UserRole + 1) if item else None
        self.open_warehouse_requested.emit(warehouse_id, self.selected_date())

    def move_selected_block(self, direction: int) -> None:
        row = self.block_table.currentRow()
        if row < 0:
            return
        item = self.block_table.item(row, 0)
        block_id = item.data(Qt.ItemDataRole.UserRole + 1) if item else None
        if block_id is None:
            return
        self._disable_sort(self.block_table)
        self.dashboard_service.move_block(int(block_id), direction)
        self.refresh_data()
        for target_row in range(self.block_table.rowCount()):
            target = self.block_table.item(target_row, 0)
            if target and target.data(Qt.ItemDataRole.UserRole + 1) == block_id:
                self.block_table.selectRow(target_row)
                break

    def restore_manual_order(self) -> None:
        self._disable_sort(self.block_table)
        self.refresh_data()

    def _disable_sort(self, table: QTableWidget) -> None:
        name = str(table.property("settings_name"))
        state = self._sort_state[name]
        state["enabled"] = False
        table.horizontalHeader().setSortIndicatorShown(False)
        self.settings.setValue(f"sort/{name}/enabled", False)
        self.settings.sync()

    def hide_selected_block(self) -> None:
        row = self.block_table.currentRow()
        item = self.block_table.item(row, 0) if row >= 0 else None
        block_id = item.data(Qt.ItemDataRole.UserRole + 1) if item else None
        if block_id is None:
            QMessageBox.information(
                self, "Скрыть блок", "Сначала выберите строку блока"
            )
            return
        self.dashboard_service.set_block_hidden(int(block_id), True)
        self.refresh_data()

    def show_hidden_block(self, block_id: int) -> None:
        self.dashboard_service.set_block_hidden(int(block_id), False)
        self.refresh_data()

    def show_all_blocks(self) -> None:
        self.dashboard_service.show_all_blocks()
        self.refresh_data()

    def archive_day(self) -> None:
        day = self.selected_date()
        answer = QMessageBox.question(
            self,
            "Закрыть сутки",
            f"Закрыть сутки {day} и отправить их в архив?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not self.workflow_service.approve_daily_summary(
            day, "technologist", "Отправлено в архив"
        ):
            QMessageBox.warning(
                self,
                "Сутки не закрыты",
                "Не введены уровни всех ёмкостей ССК или баланс кислоты невозможно распределить.",
            )
            return
        next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        QMessageBox.information(
            self,
            "Сутки в архиве",
            f"Открыты новые сутки {next_day}. Все поля ввода пусты.",
        )
        self.set_date(next_day)
