from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QDate, QEvent, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QAbstractItemDelegate,
    QApplication,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QStyledItemDelegate,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.services.dashboard import DashboardService
from core.services.regulations import RegulationService
from ui.qt.dialogs.well_order_dialog import edit_well_order


class RegulationDelegate(QStyledItemDelegate):
    """Коммитит Enter и переводит активную ячейку строго вниз."""

    def eventFilter(self, editor, event) -> bool:
        if event.type() == QEvent.Type.KeyPress and event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            table = self.parent()
            row, column = table.currentRow(), table.currentColumn()
            self.commitData.emit(editor)
            self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)
            QTimer.singleShot(0, lambda: table.activate_below(row, column))
            return True
        return super().eventFilter(editor, event)

    def setModelData(self, editor, model, index) -> None:
        text = editor.text().strip().replace(",", ".")
        try:
            text = f"{float(text):.1f}"
        except ValueError:
            pass
        model.setData(index, text, Qt.ItemDataRole.EditRole)


class RegulationTable(QTableWidget):
    """Таблица с вертикальным Enter и вставкой диапазонов из Excel."""

    def __init__(self, rows: int, columns: int):
        super().__init__(rows, columns)
        self.setItemDelegate(RegulationDelegate(self))

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste_from_clipboard()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activate_below(self.currentRow(), self.currentColumn())
            return
        super().keyPressEvent(event)

    def activate_below(self, row: int, column: int) -> None:
        if row < 0 or column < 0:
            return
        target_row = min(row + 1, self.rowCount() - 1)
        self.setCurrentCell(target_row, column)
        self.scrollToItem(self.item(target_row, column))

    def paste_from_clipboard(self) -> None:
        start_row, start_column = self.currentRow(), self.currentColumn()
        if start_row < 0 or start_column < 0:
            return
        text = QApplication.clipboard().text().replace("\r\n", "\n").rstrip("\n")
        if not text:
            return
        for row_offset, source_row in enumerate(text.split("\n")):
            target_row = start_row + row_offset
            if target_row >= self.rowCount():
                break
            for column_offset, source in enumerate(source_row.split("\t")):
                target_column = start_column + column_offset
                if target_column >= self.columnCount():
                    break
                item = self.item(target_row, target_column)
                if item is None or not (item.flags() & Qt.ItemFlag.ItemIsEditable):
                    continue
                value = source.strip().replace(" ", "").replace(",", ".")
                if not value:
                    item.setText("")
                    continue
                try:
                    item.setText(f"{float(value):.1f}")
                except ValueError:
                    continue
        last_row = min(start_row + len(text.split("\n")) - 1, self.rowCount() - 1)
        self.setCurrentCell(last_row, start_column)


class RegulationsTab(QWidget):
    """Настройка суточных регламентов по скважинам и коллекторам."""

    data_changed = pyqtSignal()

    def __init__(self, db):
        super().__init__()
        self.service = RegulationService(db)
        self._loading = False
        self._build_ui()
        self._load_blocks()
        self.set_date(DashboardService(db).get_open_date())

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 7, 8, 8)
        top = QHBoxLayout()
        title = QLabel("Регламенты полигона")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        top.addWidget(title)
        top.addStretch()
        top.addWidget(QLabel("Действуют с даты:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.dateChanged.connect(self.refresh)
        top.addWidget(self.date_edit)
        top.addWidget(QLabel("Блок:"))
        self.block_combo = QComboBox()
        self.block_combo.setMinimumWidth(180)
        self.block_combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.block_combo)
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(lambda: self.reload_structure())
        top.addWidget(refresh)
        order = QPushButton("Порядок скважин")
        order.clicked.connect(self._edit_well_order)
        top.addWidget(order)
        root.addLayout(top)

        self.status_label = QLabel()
        self.status_label.setStyleSheet(
            "padding: 5px 7px; background: #252526; border: 1px solid #454545;"
        )
        root.addWidget(self.status_label)

        note = QLabel(
            "ВР — норматив приёмистости каждой закачной скважины; "
            "ПР — норматив дебита каждой откачной скважины; "
            "кислотность задаётся для коллектора ВР и относится ко всем подключённым к нему скважинам."
        )
        note.setWordWrap(True)
        root.addWidget(note)

        self.regulation_tabs = QTabWidget()
        self.vr_table = self._table(("Скважина ВР", "Регламент ВР, м³/ч"))
        self.pr_table = self._table(("Скважина ПР", "Регламент ПР, м³/ч"))
        self.collector_table = self._table(
            ("Кислотный коллектор", "Коллектор ВР", "Регламент, г/л")
        )
        self.regulation_tabs.addTab(self.vr_table, "ВР — приёмистость")
        self.regulation_tabs.addTab(self.pr_table, "ПР — дебит")
        self.regulation_tabs.addTab(self.collector_table, "Кислотность коллекторов")
        root.addWidget(self.regulation_tabs, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        self.save_button = QPushButton("Сохранить регламент с выбранной даты")
        self.save_button.clicked.connect(self.save)
        actions.addWidget(self.save_button)
        root.addLayout(actions)

    @staticmethod
    def _table(headers: tuple[str, ...]) -> QTableWidget:
        table = RegulationTable(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        return table

    def _load_blocks(self) -> None:
        self.reload_structure(refresh_values=False)

    def reload_structure(
        self, select_block_id: int | None = None, refresh_values: bool = True
    ) -> None:
        """Повторно читает справочник блоков после его изменения."""
        selected_id = select_block_id or self.block_combo.currentData()
        self.block_combo.blockSignals(True)
        self.block_combo.clear()
        for row in self.service.list_blocks():
            self.block_combo.addItem(row["block_no"], row["id"])
        selected_index = self.block_combo.findData(selected_id)
        if selected_index >= 0:
            self.block_combo.setCurrentIndex(selected_index)
        self.block_combo.blockSignals(False)
        if refresh_values:
            self.refresh()

    def set_date(self, day: str) -> None:
        parsed = date.fromisoformat(day)
        self.date_edit.setDate(QDate(parsed.year, parsed.month, parsed.day))
        self.refresh()

    def selected_date(self) -> str:
        return self.date_edit.date().toString("yyyy-MM-dd")

    def refresh(self) -> None:
        if self._loading:
            return
        block_id = self.block_combo.currentData()
        if block_id is None:
            return
        self._loading = True
        try:
            day = self.selected_date()
            values = self.service.values_for_block(int(block_id), day)
            self._fill_wells(self.vr_table, values["vr"])
            self._fill_wells(self.pr_table, values["pr"])
            self._fill_collectors(values["collectors"])
            approved = self.service.is_approved(day)
            self.save_button.setEnabled(not approved)
            self.status_label.setText(
                f"Регламент блока на {day}"
                + (" — архив, только просмотр" if approved else " — можно изменить")
            )
        finally:
            self._loading = False

    @staticmethod
    def _read_only(text: str, item_id: int | None = None) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        if item_id is not None:
            item.setData(Qt.ItemDataRole.UserRole, item_id)
        return item

    def _fill_wells(self, table: QTableWidget, rows: list[dict]) -> None:
        table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            table.setItem(index, 0, self._read_only(row["well_no"], int(row["id"])))
            table.setItem(index, 1, QTableWidgetItem(f"{float(row['target_m3h']):.1f}"))

    def _fill_collectors(self, rows: list[dict]) -> None:
        self.collector_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            self.collector_table.setItem(
                index, 0, self._read_only(row["name"], int(row["id"]))
            )
            self.collector_table.setItem(
                index, 1, self._read_only(row.get("vr_collector") or "—")
            )
            self.collector_table.setItem(
                index, 2, QTableWidgetItem(f"{float(row['target_gpl']):.1f}")
            )

    def _edit_well_order(self) -> None:
        block_id = self.block_combo.currentData()
        tab_index = self.regulation_tabs.currentIndex()
        if tab_index == 0:
            context, well_type = "regulations_vr", "VR"
        elif tab_index == 1:
            context, well_type = "regulations_pr", "PR"
        else:
            QMessageBox.information(
                self, "Порядок скважин",
                "Для кислотных коллекторов порядок задаётся их номерами.",
            )
            return
        if edit_well_order(self, self.service.db, block_id, context, well_type):
            self.refresh()

    @staticmethod
    def _values(table: QTableWidget, value_column: int) -> list[tuple[int, float]]:
        result = []
        for row in range(table.rowCount()):
            item_id = int(table.item(row, 0).data(Qt.ItemDataRole.UserRole))
            text = table.item(row, value_column).text().strip().replace(",", ".")
            if not text:
                raise ValueError(f"Строка {row + 1}: регламент не заполнен")
            result.append((item_id, round(float(text), 1)))
        return result

    def save(self) -> None:
        block_id = self.block_combo.currentData()
        if block_id is None:
            return
        try:
            self.service.save_for_day(
                int(block_id),
                self.selected_date(),
                self._values(self.vr_table, 1),
                self._values(self.pr_table, 1),
                self._values(self.collector_table, 2),
            )
        except Exception as error:
            QMessageBox.critical(self, "Ошибка регламента", str(error))
            return
        self.data_changed.emit()
        QMessageBox.information(self, "Сохранено", "Регламент сохранён в истории")
        self.refresh()
