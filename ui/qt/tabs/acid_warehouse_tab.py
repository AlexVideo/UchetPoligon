from __future__ import annotations

from datetime import date, timedelta

from PyQt6.QtCore import QDate, QRect, QSize, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QComboBox,
    QAbstractItemView,
    QApplication,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QInputDialog,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.db.dao import Database
from core.services.acid import AcidService
from core.services.dashboard import DashboardService


class DeliveryDialog(QDialog):
    def __init__(self, warehouses: list[dict], selected_warehouse_id=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Приход кислоты по машине")
        form = QFormLayout(self)
        self.vehicle = QLineEdit()
        self.ttn = QLineEdit()
        self.mass = QDoubleSpinBox()
        self.mass.setRange(0.001, 1000)
        self.mass.setDecimals(3)
        self.mass.setValue(39.0)
        self.mass.setSuffix(" т")
        self.warehouse = QComboBox()
        for index, warehouse in enumerate(warehouses):
            self.warehouse.addItem(warehouse["name"], warehouse["id"])
            if warehouse["id"] == selected_warehouse_id:
                self.warehouse.setCurrentIndex(index)
        if selected_warehouse_id is not None:
            self.warehouse.setEnabled(False)
        form.addRow("Госномер авто *", self.vehicle)
        form.addRow("№ ТТН *", self.ttn)
        form.addRow("Масса по ТТН *", self.mass)
        form.addRow("ССК *", self.warehouse)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> dict:
        return {
            "vehicle_plate": self.vehicle.text(),
            "ttn_number": self.ttn.text(),
            "mass_t": self.mass.value(),
            "warehouse_id": self.warehouse.currentData(),
        }


class CalibrationDialog(QDialog):
    """Редактор таблицы «уровень, см → объём, м³» для одной ёмкости."""

    def __init__(self, service: AcidService, tanks: list[dict], parent=None):
        super().__init__(parent)
        self.service = service
        self.setWindowTitle("Градуировочные таблицы ёмкостей")
        self.resize(620, 720)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Ёмкость:"))
        self.tank_combo = QComboBox()
        for tank in tanks:
            self.tank_combo.addItem(tank["name"], tank["id"])
        self.tank_combo.currentIndexChanged.connect(self.load_table)
        top.addWidget(self.tank_combo, 1)
        layout.addLayout(top)
        layout.addWidget(QLabel(
            "Два столбца: уровень в сантиметрах и соответствующий объём кислоты в м³. "
            "Можно скопировать диапазон из Excel и нажать «Вставить из Excel»."
        ))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(("Уровень, см", "Объём, м³"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        row_actions = QHBoxLayout()
        add_row = QPushButton("Добавить строку")
        add_row.clicked.connect(lambda: self.table.insertRow(self.table.rowCount()))
        delete_row = QPushButton("Удалить строку")
        delete_row.clicked.connect(self.delete_selected_rows)
        paste = QPushButton("Вставить из Excel")
        paste.clicked.connect(self.paste_excel)
        test = QPushButton("Тестовая 300 м³")
        test.clicked.connect(self.generate_test)
        for button in (add_row, delete_row, paste, test):
            row_actions.addWidget(button)
        layout.addLayout(row_actions)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Close
        )
        buttons.accepted.connect(self.save_table)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.load_table()

    def load_table(self) -> None:
        tank_id = self.tank_combo.currentData()
        rows = self.service.list_calibration(int(tank_id)) if tank_id is not None else []
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            self.table.setItem(index, 0, QTableWidgetItem(str(row["cm"])))
            self.table.setItem(index, 1, QTableWidgetItem(f"{float(row['volume_m3']):.6f}"))

    def delete_selected_rows(self) -> None:
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)

    def paste_excel(self) -> None:
        text = QApplication.clipboard().text().replace("\r\n", "\n").strip()
        parsed = []
        try:
            for line in text.split("\n"):
                cells = line.split("\t")
                if len(cells) < 2:
                    continue
                cm = int(float(cells[0].strip().replace(",", ".")))
                volume = float(cells[1].strip().replace(" ", "").replace(",", "."))
                parsed.append((cm, volume))
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка вставки", str(error))
            return
        if not parsed:
            QMessageBox.warning(self, "Ошибка вставки", "В буфере нет двух столбцов")
            return
        self.table.setRowCount(len(parsed))
        for row, (cm, volume) in enumerate(parsed):
            self.table.setItem(row, 0, QTableWidgetItem(str(cm)))
            self.table.setItem(row, 1, QTableWidgetItem(str(volume)))

    def _points(self) -> list[tuple[int, float]]:
        points = []
        for row in range(self.table.rowCount()):
            cm_item, volume_item = self.table.item(row, 0), self.table.item(row, 1)
            if not cm_item or not volume_item or not cm_item.text().strip() or not volume_item.text().strip():
                continue
            points.append((
                int(float(cm_item.text().strip().replace(",", "."))),
                float(volume_item.text().strip().replace(" ", "").replace(",", ".")),
            ))
        return points

    def save_table(self) -> None:
        try:
            self.service.replace_calibration(
                int(self.tank_combo.currentData()), self._points()
            )
        except Exception as error:
            QMessageBox.critical(self, "Ошибка градуировки", str(error))
            return
        QMessageBox.information(self, "Сохранено", "Градуировочная таблица сохранена")

    def generate_test(self) -> None:
        answer = QMessageBox.question(
            self, "Тестовая градуировка",
            "Заменить таблицу линейной градуировкой 0–600 см = 0–300 м³?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.service.generate_cylindrical_calibration(int(self.tank_combo.currentData()))
        self.load_table()


class GroupedAcidHeader(QHeaderView):
    """Двухуровневая шапка: ССК-группы и отдельные блоки."""

    def __init__(
        self,
        groups: list[tuple[str, int, int]],
        subheaders: list[str],
        parent=None,
    ):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.groups = groups
        self.subheaders = subheaders
        self.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSectionsClickable(False)
        self.setMinimumHeight(48)

    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        return QSize(base.width(), 48)

    def paintEvent(self, event) -> None:
        painter = QPainter(self.viewport())
        painter.setClipRect(event.rect())
        half = self.height() // 2
        background = QColor("#2D2D30")
        border = QPen(QColor("#505050"))
        text_color = QColor("#F2F2F2")
        painter.setPen(border)

        normal_font = painter.font()
        for column, text in enumerate(self.subheaders):
            if self.isSectionHidden(column):
                continue
            rect = QRect(
                self.sectionViewportPosition(column),
                half,
                self.sectionSize(column),
                self.height() - half,
            )
            painter.fillRect(rect, background)
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
            painter.setPen(text_color)
            label = painter.fontMetrics().elidedText(
                text,
                Qt.TextElideMode.ElideRight,
                max(0, rect.width() - 6),
            )
            painter.drawText(rect.adjusted(3, 0, -3, 0), Qt.AlignmentFlag.AlignCenter, label)
            painter.setPen(border)

        bold_font = painter.font()
        bold_font.setBold(True)
        painter.setFont(bold_font)
        for label, first_column, count in self.groups:
            visible = [
                column
                for column in range(first_column, first_column + count)
                if not self.isSectionHidden(column)
            ]
            if not visible:
                continue
            left = min(self.sectionViewportPosition(column) for column in visible)
            right = max(
                self.sectionViewportPosition(column) + self.sectionSize(column)
                for column in visible
            )
            rect = QRect(left, 0, right - left, half)
            painter.fillRect(rect, background)
            painter.setPen(border)
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
            painter.setPen(text_color)
            group_text = painter.fontMetrics().elidedText(
                label,
                Qt.TextElideMode.ElideRight,
                max(0, rect.width() - 6),
            )
            painter.drawText(rect.adjusted(3, 0, -3, 0), Qt.AlignmentFlag.AlignCenter, group_text)
        painter.setFont(normal_font)


class AcidHistoryDialog(QDialog):
    """Единая суточная матрица кислоты по ССК, ЦППР и блокам."""

    def __init__(self, service: AcidService, end_day: date, parent=None):
        super().__init__(parent)
        self.service = service
        self.setWindowTitle("Приход, расход и остатки серной кислоты")
        self.resize(1500, 760)
        layout = QVBoxLayout(self)

        saved_from, saved_to = service.acid_history_bounds()
        if saved_to:
            end_day = date.fromisoformat(saved_to)
            start_day = date.fromisoformat(saved_from) if saved_from else end_day
        else:
            start_day = end_day - timedelta(days=29)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("С:"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate(start_day.year, start_day.month, start_day.day))
        filters.addWidget(self.date_from)
        filters.addWidget(QLabel("По:"))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate(end_day.year, end_day.month, end_day.day))
        filters.addWidget(self.date_to)
        load_button = QPushButton("Показать")
        load_button.clicked.connect(self.load_history)
        filters.addWidget(load_button)
        export_button = QPushButton("Экспорт в Excel")
        export_button.clicked.connect(self.export_excel)
        filters.addWidget(export_button)
        filters.addStretch()
        layout.addLayout(filters)

        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        layout.addWidget(self.table, 1)

        self.summary_label = QLabel()
        self.summary_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.summary_label)
        close_button = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_button.rejected.connect(self.reject)
        layout.addWidget(close_button)
        self.load_history()

    @staticmethod
    def _number(value, decimals: int = 3) -> str:
        return "" if value is None else f"{float(value):.{decimals}f}"

    @staticmethod
    def _date_text(value: str) -> str:
        return QDate.fromString(value, "yyyy-MM-dd").toString("dd.MM.yyyy")

    def load_history(self) -> None:
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        if date_from > date_to:
            QMessageBox.warning(
                self, "Период истории", "Начальная дата не может быть позже конечной"
            )
            return
        warehouses = self.service.list_warehouses()
        blocks = self.service.acid_report_blocks()
        stock_rows = self.service.warehouse_stock_history(date_from, date_to)
        consumer_rows = self.service.acid_consumers_history(date_from, date_to)

        groups: list[tuple[str, int, int]] = [("", 0, 1)]
        subheaders = ["Дата"]
        column = 1
        for warehouse in warehouses:
            groups.append((warehouse["name"], column, 3))
            subheaders.extend(("Приход", "Расход", "Остаток"))
            column += 3
        groups.append(("Общий", column, 3))
        subheaders.extend(("Приход", "Расход", "Остаток"))
        column += 3
        cppr_column = column
        groups.append(("ЦППР", column, 1))
        subheaders.append("")
        column += 1
        block_columns: dict[int, int] = {}
        for block in blocks:
            block_columns[block["id"]] = column
            groups.append((block["block_no"], column, 1))
            subheaders.append("")
            column += 1

        self.table.clear()
        self.table.setColumnCount(column)
        self.table.setHorizontalHeaderLabels(subheaders)
        self._groups = groups
        self._subheaders = subheaders
        self._cppr_column = cppr_column
        header = GroupedAcidHeader(groups, subheaders, self.table)
        self.table.setHorizontalHeader(header)
        self.table.setColumnWidth(0, 94)
        for index in range(1, cppr_column):
            self.table.setColumnWidth(index, 78)
        self.table.setColumnWidth(cppr_column, 72)
        for index in block_columns.values():
            self.table.setColumnWidth(index, 76)

        stock_by_key = {
            (row["date"], row["warehouse_id"]): row for row in stock_rows
        }
        block_by_key = {
            (row["date"], row["consumer_id"]): row["consumption_t"]
            for row in consumer_rows
            if row["consumer_type"] == "Блок"
        }
        cppr_by_date: dict[str, float] = {}
        for row in consumer_rows:
            if row["consumer_type"] == "ЦППР":
                cppr_by_date[row["date"]] = (
                    cppr_by_date.get(row["date"], 0.0)
                    + float(row["consumption_t"])
                )

        start = date.fromisoformat(date_from)
        end = date.fromisoformat(date_to)
        days = []
        current = end
        while current >= start:
            days.append(current.isoformat())
            current -= timedelta(days=1)
        self.table.setRowCount(len(days))

        total_receipt = total_consumption = 0.0
        for row_index, day in enumerate(days):
            values: list[str] = [self._date_text(day)]
            day_stock = []
            for warehouse in warehouses:
                stock = stock_by_key.get((day, warehouse["id"]))
                day_stock.append(stock)
                if stock:
                    values.extend((
                        self._number(stock["receipt_t"]),
                        self._number(stock["consumption_t"]),
                        self._number(stock["current_balance_t"]),
                    ))
                else:
                    values.extend(("", "", ""))
            available = [row for row in day_stock if row]
            if available:
                receipt = sum(row["receipt_t"] for row in available)
                consumption = sum(row["consumption_t"] for row in available)
                balance = sum(row["current_balance_t"] for row in available)
                total_receipt += receipt
                total_consumption += consumption
                values.extend((
                    self._number(receipt),
                    self._number(consumption),
                    self._number(balance),
                ))
            else:
                values.extend(("", "", ""))
            values.append(self._number(cppr_by_date.get(day), 2))
            values.extend(
                self._number(block_by_key.get((day, block["id"])))
                for block in blocks
            )

            for column_index, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                    if column_index == 0
                    else Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self.table.setItem(row_index, column_index, item)

        self.summary_label.setText(
            f"Период: {self._date_text(date_from)}–{self._date_text(date_to)}  |  "
            f"Приход: {total_receipt:.3f} т  |  "
            f"Расход: {total_consumption:.3f} т  |  "
            f"ЦППР: {sum(cppr_by_date.values()):.2f} т"
        )

    def export_excel(self) -> None:
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        if date_from > date_to:
            QMessageBox.warning(
                self, "Период истории", "Начальная дата не может быть позже конечной"
            )
            return
        self.load_history()
        default_name = f"Кислота_{date_from}_{date_to}.xlsx"
        path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Экспорт прихода и расхода кислоты",
            default_name,
            "Excel (*.xlsx)",
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            self.write_excel(path)
            QMessageBox.information(
                self,
                "Экспорт завершён",
                f"В файл записано суток: {self.table.rowCount()}\n{path}",
            )
        except Exception as error:
            QMessageBox.critical(self, "Ошибка экспорта", str(error))

    def write_excel(self, path: str) -> None:
        """Записать показанную матрицу в Excel с двухуровневой шапкой."""
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Кислота"
        sheet.sheet_view.showGridLines = False

        dark_fill = PatternFill("solid", fgColor="4B5D68")
        light_fill = PatternFill("solid", fgColor="D9E2E8")
        total_fill = PatternFill("solid", fgColor="E2F0D9")
        white_bold = Font(color="FFFFFF", bold=True)
        dark_bold = Font(color="1F1F1F", bold=True)
        thin_side = Side(style="thin", color="808080")
        medium_side = Side(style="medium", color="606060")
        thin_border = Border(
            left=thin_side, right=thin_side, top=thin_side, bottom=thin_side
        )

        group_starts = set()
        for label, first_column, count in self._groups:
            excel_column = first_column + 1
            group_starts.add(excel_column)
            if count > 1:
                sheet.merge_cells(
                    start_row=1,
                    start_column=excel_column,
                    end_row=1,
                    end_column=excel_column + count - 1,
                )
            sheet.cell(1, excel_column, label)

        for column, label in enumerate(self._subheaders, start=1):
            sheet.cell(2, column, label)

        for row in range(1, 3):
            for column in range(1, self.table.columnCount() + 1):
                cell = sheet.cell(row, column)
                cell.fill = dark_fill if row == 1 else light_fill
                cell.font = white_bold if row == 1 else dark_bold
                cell.alignment = Alignment(
                    horizontal="center", vertical="center", wrap_text=True
                )
                cell.border = thin_border
        sheet.row_dimensions[1].height = 23
        sheet.row_dimensions[2].height = 23

        for table_row in range(self.table.rowCount()):
            excel_row = table_row + 3
            for column in range(self.table.columnCount()):
                text = self.table.item(table_row, column).text().strip()
                cell = sheet.cell(excel_row, column + 1)
                if column == 0:
                    parsed = QDate.fromString(text, "dd.MM.yyyy")
                    cell.value = parsed.toPyDate() if parsed.isValid() else text
                    cell.number_format = "dd.mm.yyyy"
                    cell.alignment = Alignment(horizontal="center")
                else:
                    cell.value = float(text.replace(",", ".")) if text else None
                    cell.number_format = (
                        "0.00" if column == self._cppr_column else "0.000"
                    )
                    cell.alignment = Alignment(horizontal="right")
                cell.border = thin_border

        overall_start = 1 + len(self.service.list_warehouses()) * 3
        for row in range(1, self.table.rowCount() + 3):
            for column in range(overall_start + 1, overall_start + 4):
                sheet.cell(row, column).fill = (
                    dark_fill if row == 1 else
                    light_fill if row == 2 else
                    total_fill
                )

        for column in group_starts:
            for row in range(1, self.table.rowCount() + 3):
                cell = sheet.cell(row, column)
                current = cell.border
                cell.border = Border(
                    left=medium_side,
                    right=current.right,
                    top=current.top,
                    bottom=current.bottom,
                )

        sheet.column_dimensions["A"].width = 13
        for column in range(2, self.table.columnCount() + 1):
            sheet.column_dimensions[get_column_letter(column)].width = (
                11 if column <= self._cppr_column + 1 else 12
            )
        sheet.freeze_panes = "B3"
        sheet.print_title_rows = "1:2"
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        workbook.save(path)


class AcidWarehouseTab(QWidget):
    """Единственное место ручного ввода фактической кислоты."""

    data_changed = pyqtSignal()
    LEVEL_COLUMNS = (
        "ССК",
        "Ёмкость",
        "Плотность, кг/м³",
        "Начало, см",
        "Остаток на начало, т",
        "Съём 00:00, см",
        "Объём на конец, м³",
        "Остаток на конец, т",
    )
    DELIVERY_COLUMNS = (
        "Авто",
        "№ ТТН",
        "ССК",
        "Масса, т",
    )
    CONTROL_COLUMNS = (
        "ССК",
        "Назначение",
        "Qобщ предыдущий, м³",
        "Qобщ текущий, м³",
        "Разница, м³",
        "Плотность, кг/м³",
        "Qобщ, т",
        "ЦППР, т",
        "На полигон по балансу, т",
        "Отклонение Qобщ, т",
    )

    def __init__(self, db: Database | None = None):
        super().__init__()
        self.db = db or Database()
        self.service = AcidService(self.db)
        self.dashboard_service = DashboardService(self.db)
        self._warehouse_id: int | None = None
        self._level_rows: list[dict] = []
        self._delivery_ids: list[int] = []
        self._control_rows: list[dict] = []
        self._updating_levels = False
        self._updating_controls = False
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(600)
        self._autosave_timer.timeout.connect(self._autosave_levels)
        self._control_autosave_timer = QTimer(self)
        self._control_autosave_timer.setSingleShot(True)
        self._control_autosave_timer.setInterval(600)
        self._control_autosave_timer.timeout.connect(self._autosave_controls)
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.title_label = QLabel("Склад серной кислоты")
        self.title_label.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout.addWidget(self.title_label)
        top = QHBoxLayout()
        top.addWidget(QLabel("Дата суток:"))
        self.day_edit = QDateEdit()
        self.day_edit.setCalendarPopup(True)
        yesterday = date.today() - timedelta(days=1)
        self.day_edit.setDate(QDate(yesterday.year, yesterday.month, yesterday.day))
        self.day_edit.dateChanged.connect(self.refresh)
        top.addWidget(self.day_edit)
        top.addStretch()
        layout.addLayout(top)
        self.balance_label = QLabel()
        self.balance_label.setStyleSheet("padding: 8px; background: #252526;")
        layout.addWidget(self.balance_label)

        control_header = QHBoxLayout()
        control_header.addWidget(QLabel(
            "Контроль подачи: Qобщ хранится как накопительный счётчик и "
            "не влияет на распределение кислоты"
        ))
        control_header.addStretch()
        self.cppr_supplier_button = QPushButton("Назначить ССК для ЦППР")
        self.cppr_supplier_button.clicked.connect(self.assign_cppr_supplier)
        control_header.addWidget(self.cppr_supplier_button)
        self.acid_history_button = QPushButton("Приход, расход и остатки")
        self.acid_history_button.clicked.connect(self.open_acid_history)
        control_header.addWidget(self.acid_history_button)
        layout.addLayout(control_header)
        self.control_table = QTableWidget(0, len(self.CONTROL_COLUMNS))
        self.control_table.setHorizontalHeaderLabels(self.CONTROL_COLUMNS)
        self.control_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.control_table.horizontalHeader().setStretchLastSection(True)
        self.control_table.itemChanged.connect(self._control_changed)
        layout.addWidget(self.control_table)

        level_header = QHBoxLayout()
        level_header.addWidget(QLabel(
            "Закрывающий съём уровней по ёмкостям — ежедневно в 00:00"
        ))
        level_header.addStretch()
        self.calibration_button = QPushButton("Градуировочные таблицы")
        self.calibration_button.clicked.connect(self.open_calibrations)
        level_header.addWidget(self.calibration_button)
        layout.addLayout(level_header)
        self.level_table = QTableWidget(0, len(self.LEVEL_COLUMNS))
        self.level_table.setHorizontalHeaderLabels(self.LEVEL_COLUMNS)
        self.level_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.level_table.itemChanged.connect(self._level_changed)
        layout.addWidget(self.level_table)

        deliveries_header = QHBoxLayout()
        deliveries_header.addWidget(QLabel("Приходы по машинам — источник прихода склада"))
        deliveries_header.addStretch()
        self.add_delivery_button = QPushButton("Добавить машину")
        self.add_delivery_button.clicked.connect(self.add_delivery)
        self.delete_delivery_button = QPushButton("Удалить выбранную")
        self.delete_delivery_button.clicked.connect(self.delete_delivery)
        deliveries_header.addWidget(self.add_delivery_button)
        deliveries_header.addWidget(self.delete_delivery_button)
        layout.addLayout(deliveries_header)
        self.delivery_table = QTableWidget(0, len(self.DELIVERY_COLUMNS))
        self.delivery_table.setHorizontalHeaderLabels(self.DELIVERY_COLUMNS)
        self.delivery_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.delivery_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.delivery_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.delivery_table)

    def selected_date(self) -> str:
        return self.day_edit.date().toString("yyyy-MM-dd")

    def set_context(self, warehouse_id: int | None, day: str) -> None:
        # Вкладка ССК всегда показывает все склады и все ёмкости.
        self._warehouse_id = None
        parsed = date.fromisoformat(day)
        self.day_edit.setDate(QDate(parsed.year, parsed.month, parsed.day))
        self.refresh()

    def _number(self, row: int, column: int) -> float | None:
        item = self.level_table.item(row, column)
        text = item.text().strip().replace(",", ".") if item else ""
        return float(text) if text else None

    def _control_number(self, row: int, column: int) -> float | None:
        item = self.control_table.item(row, column)
        text = item.text().strip().replace(",", ".") if item else ""
        return float(text) if text else None

    def refresh(self) -> None:
        day = self.selected_date()
        self.title_label.setText("Склады серной кислоты — все ССК")
        self._control_rows = self.service.warehouse_control_sheet(day)
        self._updating_controls = True
        self.control_table.blockSignals(True)
        self.control_table.setRowCount(len(self._control_rows))
        for row_index, control in enumerate(self._control_rows):
            values = (
                control["warehouse_name"],
                "Подаёт в ЦППР" if control["supplies_cppr"] else "Только полигон",
                self._format_optional(control["previous_q_total_counter_m3"], 3),
                self._format_optional(control["q_total_counter_m3"], 3),
                self._format_optional(control["q_total_volume_m3"], 3),
                self._format_optional(control["density_kg_m3"], 1),
                self._format_optional(control["q_total_consumption_t"], 3),
                self._format_optional(control["cppr_consumption_t"], 2),
                self._format_optional(control["polygon_consumption_t"], 3),
                self._format_optional(control["q_total_delta_t"], 3),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                editable = column == 3 or (
                    column == 7 and control["supplies_cppr"]
                )
                if not editable:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.control_table.setItem(row_index, column, item)
        self.control_table.blockSignals(False)
        self._updating_controls = False

        self._level_rows = self.service.level_sheet(day)
        self._updating_levels = True
        self.level_table.blockSignals(True)
        self.level_table.setRowCount(len(self._level_rows))
        for row_index, level in enumerate(self._level_rows):
            values = (
                level["warehouse_name"],
                level["tank_name"],
                f"{float(level['density_kg_m3']):.1f}",
                str(int(level["level_begin_cm"] or 0)),
                f"{float(level['level_begin_t']):.3f}",
                "" if level["level_end_cm"] is None else str(int(level["level_end_cm"])),
                "" if level["level_end_m3"] is None else f"{float(level['level_end_m3']):.3f}",
                "" if level["level_end_t"] is None else f"{float(level['level_end_t']):.3f}",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column not in (2, 5):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.level_table.setItem(row_index, column, item)
        self.level_table.blockSignals(False)
        self._updating_levels = False

        deliveries = self.service.list_deliveries(day)
        self._delivery_ids = [row["id"] for row in deliveries]
        self.delivery_table.setRowCount(len(deliveries))
        for row_index, row in enumerate(deliveries):
            values = (
                row["vehicle_plate"],
                row["ttn_number"],
                row["warehouse_name"],
                f"{row['mass_t']:.3f}",
            )
            for column, value in enumerate(values):
                self.delivery_table.setItem(row_index, column, QTableWidgetItem(str(value)))
        state = self.service.get_acid_reconciliation_summary(day)
        approved = state["status"] == "approved"
        self.level_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
            if approved
            else QAbstractItemView.EditTrigger.AllEditTriggers
        )
        self.control_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
            if approved
            else QAbstractItemView.EditTrigger.AllEditTriggers
        )
        self.cppr_supplier_button.setEnabled(not approved)
        for button in (
            self.add_delivery_button,
            self.delete_delivery_button,
        ):
            button.setEnabled(not approved)
        self.balance_label.setText(
            f"Факт склада: {state['warehouse_consumption_t']:.3f} т  |  "
            f"ЦППР: {state['cppr_consumption_t']:.2f} т  |  "
            f"На полигон: {state['polygon_consumption_t']:.3f} т  |  "
            f"Распределено по блокам: {state['distributed_t']:.3f} т  |  "
            f"Δ: {state['delta_t']:.3f} т  |  Статус: {state['status']}"
            f"{' (только просмотр)' if approved else ''}"
        )

    @staticmethod
    def _format_optional(value, decimals: int) -> str:
        return "" if value is None else f"{float(value):.{decimals}f}"

    def assign_cppr_supplier(self) -> None:
        warehouses = self.service.list_warehouses()
        if not warehouses:
            return
        labels = ["Не назначен", *[row["name"] for row in warehouses]]
        current = next(
            (
                index + 1
                for index, row in enumerate(warehouses)
                if row["supplies_cppr"]
            ),
            0,
        )
        selected, accepted = QInputDialog.getItem(
            self,
            "ССК для ЦППР",
            "Какой склад подаёт кислоту в ЦППР:",
            labels,
            current,
            False,
        )
        if not accepted:
            return
        warehouse_id = None
        if selected != "Не назначен":
            warehouse_id = next(
                row["id"] for row in warehouses if row["name"] == selected
            )
        self.service.set_cppr_supplier(warehouse_id)
        self.data_changed.emit()
        self.refresh()

    def open_acid_history(self) -> None:
        AcidHistoryDialog(
            self.service,
            date.fromisoformat(self.selected_date()),
            self,
        ).exec()

    def _control_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_controls or item.column() not in (3, 7):
            return
        self._control_autosave_timer.start()

    def _autosave_controls(self) -> None:
        if self._updating_controls:
            return
        try:
            for row_index, control in enumerate(self._control_rows):
                self.service.upsert_warehouse_control(
                    self.selected_date(),
                    control["warehouse_id"],
                    self._control_number(row_index, 3),
                    (
                        self._control_number(row_index, 7)
                        if control["supplies_cppr"]
                        else None
                    ),
                )
            self.service.recalculate_and_store(self.selected_date())
            self.data_changed.emit()
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Проверьте данные ССК", str(exc))
            self.refresh()
    def _level_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_levels or item.column() not in (2, 5):
            return
        self._recalculate_level_row(item.row())
        self._autosave_timer.start()

    def _autosave_levels(self) -> None:
        """Сохраняет введённую часть съёма и сразу обновляет общую сводку."""
        if self._updating_levels:
            return
        try:
            for row_index, level in enumerate(self._level_rows):
                density = self._number(row_index, 2)
                if density is None or density <= 0:
                    return
                self.service.upsert_tank_density(
                    self.selected_date(), level["tank_id"], density
                )
                end_cm = self._number(row_index, 5)
                if end_cm is None:
                    continue
                self.service.upsert_level_cm(
                    self.selected_date(),
                    level["tank_id"],
                    int(round(end_cm)),
                    density,
                    recalculate=False,
                )
            self.service.recalculate_and_store(self.selected_date())
            self.data_changed.emit()
        except Exception as exc:
            self.balance_label.setText(f"Не удалось автосохранить съём: {exc}")

    def _recalculate_level_row(self, row: int) -> None:
        end_cm = self._number(row, 5)
        density = self._number(row, 2)
        self.level_table.blockSignals(True)
        try:
            if end_cm is None or density is None or density <= 0:
                volume = tons = None
            else:
                volume = self.service.calibrated_volume(
                    self._level_rows[row]["tank_id"], int(round(end_cm))
                )
                tons = volume * density / 1000.0
            self.level_table.item(row, 6).setText(
                "" if volume is None else f"{volume:.3f}"
            )
            self.level_table.item(row, 7).setText(
                "" if tons is None else f"{tons:.3f}"
            )
            self.level_table.item(row, 5).setToolTip("")
        except Exception as error:
            self.level_table.item(row, 6).setText("")
            self.level_table.item(row, 7).setText("")
            self.level_table.item(row, 5).setToolTip(str(error))
        finally:
            self.level_table.blockSignals(False)

    def open_calibrations(self) -> None:
        tanks = self.service.list_tanks()
        if not tanks:
            QMessageBox.warning(self, "Нет ёмкостей", "Для выбранного ССК нет ёмкостей")
            return
        CalibrationDialog(self.service, tanks, self).exec()
        self.refresh()

    def add_delivery(self) -> None:
        warehouses = self.service.list_warehouses()
        if not warehouses:
            QMessageBox.warning(self, "Нет ССК", "Сначала добавьте ССК в справочник")
            return
        dialog = DeliveryDialog(warehouses, self._warehouse_id, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.service.add_delivery(self.selected_date(), **dialog.values())
            self.data_changed.emit()
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Проверьте приход", str(exc))

    def delete_delivery(self) -> None:
        row = self.delivery_table.currentRow()
        if row < 0:
            return
        if QMessageBox.question(self, "Удаление", "Удалить выбранный приход?") != (
            QMessageBox.StandardButton.Yes
        ):
            return
        self.service.delete_delivery(self._delivery_ids[row])
        self.data_changed.emit()
        self.refresh()

    def recalculate(self, show_message: bool = True) -> None:
        result = self.service.recalculate_and_store(self.selected_date())
        self.data_changed.emit()
        self.refresh()
        if show_message:
            if result["status"] == "allocated":
                QMessageBox.information(
                    self,
                    "Распределено",
                    f"{result['warehouse_consumption_t']:.3f} т распределено по кислотным расходомерам",
                )
            else:
                details = result.get("level_errors") or []
                QMessageBox.warning(
                    self,
                    "Недостаточно данных",
                    ("\n".join(item["message"] for item in details)
                     if details else "Нужны корректные уровни ССК и показания кислотных расходомеров."),
                )
