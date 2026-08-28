from __future__ import annotations

import json

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.services.structure import StructureService
from ui.qt.dialogs.well_order_dialog import edit_well_order


class PolygonGeometryDialog(QDialog):
    """Edit polygon vertices while keeping GeoJSON as an internal format."""

    def __init__(self, geometry: str = "", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.resize(700, 480)
        self.setStyleSheet(
            "QDialog { background:#1E1E1E; border:1px solid #505050; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(12, 7, 7, 4)
        title = QLabel("Полигон блока для карты")
        title.setStyleSheet("font-weight:700; font-size:14px;")
        close = QPushButton("×")
        close.setToolTip("Закрыть")
        close.setFixedSize(32, 28)
        close.setStyleSheet(
            "QPushButton{background:#3A3A3A;color:#FFFFFF;"
            "border:1px solid #606060;font-size:20px;font-weight:700;}"
            "QPushButton:hover{background:#C42B1C;}"
        )
        close.clicked.connect(self.reject)
        title_row.addWidget(title)
        title_row.addStretch()
        title_row.addWidget(close)
        root.addLayout(title_row)

        help_text = QLabel(
            "Введите точки границы по порядку. Минимум три точки. "
            "Замыкать контур повторением первой точки не нужно."
        )
        help_text.setWordWrap(True)
        help_text.setStyleSheet("color:#C8D7E3; padding:4px 12px;")
        root.addWidget(help_text)

        self.points = QTableWidget(0, 3)
        self.points.setHorizontalHeaderLabels(("Точка", "Y", "X"))
        self.points.verticalHeader().setVisible(False)
        self.points.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.points.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.points.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        root.addWidget(self.points, 1)

        point_actions = QHBoxLayout()
        add_point = QPushButton("Добавить точку")
        add_point.clicked.connect(lambda: self.add_point())
        remove_point = QPushButton("Удалить точку")
        remove_point.clicked.connect(lambda: self.remove_point())
        point_actions.addWidget(add_point)
        point_actions.addWidget(remove_point)
        point_actions.addStretch()
        root.addLayout(point_actions)

        self.error = QLabel()
        self.error.setStyleSheet("color:#FF8080; padding:0 10px;")
        root.addWidget(self.error)

        actions = QHBoxLayout()
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Сохранить")
        save.clicked.connect(self._validate_and_accept)
        actions.addStretch()
        actions.addWidget(cancel)
        actions.addWidget(save)
        root.addLayout(actions)

        self._geometry = ""
        self._load_points(geometry)

    def _load_points(self, geometry_text: str) -> None:
        coordinates: list[list[float]] = []
        if geometry_text:
            try:
                geometry = json.loads(geometry_text)
                if geometry.get("type") == "Polygon":
                    coordinates = list(geometry.get("coordinates", [[]])[0])
            except (AttributeError, IndexError, TypeError, json.JSONDecodeError):
                coordinates = []
        if len(coordinates) > 1 and coordinates[0] == coordinates[-1]:
            coordinates.pop()
        for coordinate in coordinates:
            if isinstance(coordinate, list) and len(coordinate) >= 2:
                self.add_point(coordinate[0], coordinate[1])
        while self.points.rowCount() < 3:
            self.add_point()

    def add_point(self, x=None, y=None) -> None:
        row = self.points.rowCount()
        self.points.insertRow(row)
        number = QTableWidgetItem(str(row + 1))
        number.setFlags(number.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.points.setItem(row, 0, number)
        self.points.setItem(row, 1, QTableWidgetItem("" if y is None else str(y)))
        self.points.setItem(row, 2, QTableWidgetItem("" if x is None else str(x)))
        self.points.setCurrentCell(row, 1)

    def remove_point(self) -> None:
        row = self.points.currentRow()
        if row < 0:
            row = self.points.rowCount() - 1
        if row >= 0:
            self.points.removeRow(row)
        for index in range(self.points.rowCount()):
            self.points.item(index, 0).setText(str(index + 1))

    def _validate_and_accept(self) -> None:
        coordinates: list[list[float]] = []
        for row in range(self.points.rowCount()):
            y_text = (self.points.item(row, 1).text() if self.points.item(row, 1) else "").strip()
            x_text = (self.points.item(row, 2).text() if self.points.item(row, 2) else "").strip()
            if not x_text and not y_text:
                continue
            if not x_text or not y_text:
                self.error.setText(f"У точки {row + 1} должны быть заполнены Y и X")
                return
            try:
                coordinates.append([
                    float(x_text.replace(",", ".")),
                    float(y_text.replace(",", ".")),
                ])
            except ValueError:
                self.error.setText(f"У точки {row + 1} координаты должны быть числами")
                return
        if not coordinates:
            self._geometry = ""
            self.accept()
            return
        if len(coordinates) < 3:
            self.error.setText("Для полигона необходимо минимум три точки")
            return
        if len({tuple(point) for point in coordinates}) < 3:
            self.error.setText("Необходимо минимум три разные точки")
            return
        if coordinates[-1] == coordinates[0]:
            coordinates.pop()
        ring = coordinates + [coordinates[0]]
        self._geometry = json.dumps(
            {"type": "Polygon", "coordinates": [ring]},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        self.error.clear()
        self.accept()

    def geometry(self) -> str:
        return self._geometry


class BulkWellImportDialog(QDialog):
    """Preview and apply tab-separated well data copied from Excel."""

    def __init__(self, service: StructureService, parent=None):
        super().__init__(parent)
        self.service = service
        self.setWindowTitle("Массовое добавление скважин")
        self.resize(1000, 680)
        self._rows: list[dict] = []

        root = QVBoxLayout(self)
        description = QLabel(
            "Скопируйте строки из Excel и вставьте их ниже. Порядок 8 столбцов: "
            "Блок | Скважина | Y | X | Z | Глубина, м | Верх фильтра, м | "
            "Низ фильтра, м. Заголовок можно включить. Пустые ячейки допустимы. "
            "Заполненные данные существующих скважин не перезаписываются."
        )
        description.setWordWrap(True)
        root.addWidget(description)

        paste_row = QHBoxLayout()
        paste = QPushButton("Вставить из буфера Excel")
        paste.clicked.connect(self._paste)
        check = QPushButton("Проверить и показать изменения")
        check.clicked.connect(self._preview)
        paste_row.addWidget(paste)
        paste_row.addWidget(check)
        paste_row.addStretch()
        root.addLayout(paste_row)

        self.source = QPlainTextEdit()
        self.source.setPlaceholderText(
            "Блок\tСкважина\tY\tX\tZ\tГлубина\tВерх фильтра\tНиз фильтра"
        )
        self.source.setMaximumHeight(210)
        self.source.textChanged.connect(self._invalidate_preview)
        root.addWidget(self.source)

        self.summary = QLabel("Сначала вставьте таблицу и нажмите «Проверить».")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        self.preview = QTableWidget(0, 4)
        self.preview.setHorizontalHeaderLabels(("Строка", "Блок", "Скважина", "Что будет сделано"))
        self.preview.verticalHeader().setVisible(False)
        self.preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.preview.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.preview.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.preview.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.preview.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.preview, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        self.apply_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        self.apply_button.setText("Добавить")
        self.apply_button.setEnabled(False)
        buttons.accepted.connect(self._apply)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _paste(self) -> None:
        self.source.setPlainText(QApplication.clipboard().text())

    def _invalidate_preview(self) -> None:
        self._rows = []
        self.apply_button.setEnabled(False)

    def _preview(self) -> None:
        try:
            rows = self.service.parse_bulk_well_table(self.source.toPlainText())
            plan = self.service.preview_bulk_wells(rows)
        except Exception as error:
            self.preview.setRowCount(0)
            self.summary.setText(f"Ошибка: {error}")
            self.apply_button.setEnabled(False)
            return
        self._rows = rows
        self.preview.setRowCount(len(plan))
        for row_index, item in enumerate(plan):
            source = item["source"]
            values = (
                source["source_row"], source["block_no"], source["well_no"],
                item["message"],
            )
            for column, value in enumerate(values):
                self.preview.setItem(row_index, column, QTableWidgetItem(str(value)))
        blocks = sum(item["create_block"] for item in plan)
        wells = sum(item["create_well"] for item in plan)
        supplements = sum(bool(item["updates"]) and not item["create_well"] for item in plan)
        unchanged = sum(not item["create_well"] and not item["updates"] for item in plan)
        self.summary.setText(
            f"Проверено строк: {len(plan)}. Новых блоков: {blocks}; "
            f"новых скважин: {wells}; дополнение существующих: {supplements}; "
            f"без изменений: {unchanged}."
        )
        self.apply_button.setEnabled(True)

    def _apply(self) -> None:
        if not self._rows:
            return
        try:
            result = self.service.apply_bulk_wells(self._rows)
        except Exception as error:
            QMessageBox.critical(self, "Ошибка массового добавления", str(error))
            return
        QMessageBox.information(
            self,
            "Массовое добавление завершено",
            f"Добавлено блоков: {result['blocks']}\n"
            f"Добавлено скважин: {result['wells']}\n"
            f"Дополнено полей: {result['fields']}\n"
            f"Строк без изменений: {result['unchanged']}",
        )
        self.accept()


class WellPropertiesDialog(QDialog):
    def __init__(self, collectors: list[dict], well: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Скважина")
        form = QFormLayout(self)
        self.name = QLineEdit(well.get("well_no", "") if well else "")
        self.mode = QComboBox()
        self.mode.addItems(("ПР", "ВР"))
        if well and well.get("mode") == "VR":
            self.mode.setCurrentText("ВР")
        self.collector = QComboBox()
        self.collector.addItem("Не назначен", None)
        for item in collectors:
            self.collector.addItem(item["name"], item["id"])
            if well and item["id"] == well.get("vr_pipeline_id"):
                self.collector.setCurrentIndex(self.collector.count() - 1)
        self.diameter = QLineEdit(self._text(well, "diameter_mm"))
        self.depth = QLineEdit(self._text(well, "depth_m"))
        self.filter_from = QLineEdit(self._text(well, "filter_from_m"))
        self.filter_to = QLineEdit(self._text(well, "filter_to_m"))
        self.coord_x = QLineEdit(self._text(well, "coord_x"))
        self.coord_y = QLineEdit(self._text(well, "coord_y"))
        self.coord_z = QLineEdit(self._text(well, "coord_z"))
        for label, widget in (
            ("Наименование *", self.name), ("Тип *", self.mode),
            ("Коллектор ВР", self.collector), ("Диаметр, мм", self.diameter),
            ("Глубина от поверхности, м", self.depth),
            ("Фильтр от, м", self.filter_from), ("Фильтр до, м", self.filter_to),
            ("Координата Y", self.coord_y), ("Координата X", self.coord_x),
            ("Отметка Z", self.coord_z),
        ):
            form.addRow(label, widget)
        if well:
            self.name.setEnabled(False)
            self.mode.setEnabled(False)
            self.collector.setEnabled(False)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    @staticmethod
    def _text(row: dict | None, key: str) -> str:
        value = row.get(key) if row else None
        return "" if value is None else str(value)

    @staticmethod
    def _number(field: QLineEdit) -> float | None:
        text = field.text().strip().replace(",", ".")
        return None if not text else float(text)

    def values(self) -> dict:
        return {
            "well_no": self.name.text().strip(),
            "mode": "VR" if self.mode.currentText() == "ВР" else "PR",
            "vr_pipeline_id": self.collector.currentData(),
            "diameter_mm": self._number(self.diameter),
            "depth_m": self._number(self.depth),
            "filter_from_m": self._number(self.filter_from),
            "filter_to_m": self._number(self.filter_to),
            "coord_x": self._number(self.coord_x),
            "coord_y": self._number(self.coord_y),
            "coord_z": self._number(self.coord_z),
        }


class StructureSettingsTab(QWidget):
    """Справочники структуры полигона и назначения блоков."""

    data_changed = pyqtSignal()

    KINDS = (
        ("warehouse", "Склады ССК"),
        ("flank", "Фланги"),
        ("cell", "Ячейки ВЛ"),
        ("site", "Участки"),
    )

    def __init__(self, db):
        super().__init__()
        self.service = StructureService(db)
        self.tables: dict[str, QTableWidget] = {}
        self._block_ids: list[int] = []
        self._tank_rows: list[dict] = []
        self._well_rows: list[dict] = []
        self._building = False
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 7, 8, 8)
        root.setSpacing(7)

        header = QHBoxLayout()
        title = QLabel("Настройка структуры полигона")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        header.addWidget(title)
        header.addStretch()
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        root.addLayout(header)

        coordinate_row = QHBoxLayout()
        coordinate_row.addWidget(QLabel("Общая система координат:"))
        self.coordinate_system = QLineEdit()
        self.coordinate_system.setPlaceholderText("Не задана")
        coordinate_row.addWidget(self.coordinate_system, 1)
        save_coordinate_system = QPushButton("Сохранить")
        save_coordinate_system.clicked.connect(self.save_coordinate_system)
        coordinate_row.addWidget(save_coordinate_system)
        root.addLayout(coordinate_row)

        note = QLabel(
            "Справочники: ССК, Фланги, Ячейки, Участки и Блоки. "
            "Ёмкости принадлежат ССК; коллекторы, кислотные узлы и скважины — блоку. "
            "Координаты и GeoJSON-полигоны сохраняются для будущей карты."
        )
        note.setStyleSheet("color: #C8D7E3; padding: 3px;")
        root.addWidget(note)

        self.directory_tabs = QTabWidget()
        root.addWidget(self.directory_tabs, 1)

        ssk_page = QWidget()
        ssk_layout = QVBoxLayout(ssk_page)
        ssk_layout.addWidget(self._reference_group("warehouse", "ССК"))

        cell_page = QWidget()
        cell_layout = QVBoxLayout(cell_page)
        cell_layout.addWidget(self._reference_group("cell", "Ячейки"))
        cell_layout.addStretch()

        flank_page = QWidget()
        flank_layout = QVBoxLayout(flank_page)
        flank_layout.addWidget(self._reference_group("flank", "Фланги"))
        flank_layout.addStretch()

        site_page = QWidget()
        site_layout = QVBoxLayout(site_page)
        site_layout.addWidget(self._reference_group("site", "Участки"))
        site_layout.addStretch()

        block_page = QWidget()
        block_layout = QVBoxLayout(block_page)

        tank_group = QGroupBox("Ёмкости серной кислоты")
        tank_layout = QVBoxLayout(tank_group)
        tank_layout.setContentsMargins(5, 7, 5, 5)
        self.tanks_table = QTableWidget(0, 5)
        self.tanks_table.setHorizontalHeaderLabels(
            (
                "Наименование", "ССК", "Строк градуировки",
                "Макс. уровень, см", "Макс. объём, м³",
            )
        )
        self.tanks_table.verticalHeader().setVisible(False)
        self.tanks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tanks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tanks_table.setMaximumHeight(190)
        self.tanks_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        tank_layout.addWidget(self.tanks_table)
        tank_actions = QHBoxLayout()
        for text, handler in (
            ("Добавить ёмкость", self.add_tank),
            ("Переименовать", self.rename_tank),
            ("Перенести в ССК", self.move_tank),
            ("Градуировка", self.edit_tank_calibration),
            ("Удалить", self.delete_tank),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            tank_actions.addWidget(button)
        tank_actions.addStretch()
        tank_layout.addLayout(tank_actions)
        ssk_layout.addWidget(tank_group, 1)
        self.directory_tabs.addTab(ssk_page, "ССК")
        self.directory_tabs.addTab(flank_page, "Фланги")
        self.directory_tabs.addTab(cell_page, "Ячейки")
        self.directory_tabs.addTab(site_page, "Участки")

        assignment_group = QGroupBox("Назначение блоков")
        assignment_layout = QVBoxLayout(assignment_group)
        assignment_layout.setContentsMargins(5, 7, 5, 5)
        self.blocks_table = QTableWidget(0, 8)
        self.blocks_table.setHorizontalHeaderLabels(
            (
                "Блок", "Фланг", "ССК", "Ячейка", "Участок",
                "Коллекторов ВР / узлов кислоты", "Скважин",
                "Полигон",
            )
        )
        self.blocks_table.setAlternatingRowColors(True)
        self.blocks_table.verticalHeader().setVisible(False)
        self.blocks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header_view = self.blocks_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in range(1, 8):
            header_view.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        assignment_layout.addWidget(self.blocks_table)
        actions = QHBoxLayout()
        for text, handler in (
            ("Добавить блок", self.add_block),
            ("Переименовать", self.rename_block),
            ("Полигон для карты", self.edit_block_geometry),
            ("Удалить", self.delete_block),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            actions.addWidget(button)
        actions.addStretch()
        save = QPushButton("Сохранить назначения")
        save.clicked.connect(self.save_assignments)
        actions.addWidget(save)
        assignment_layout.addLayout(actions)

        wells_group = QGroupBox("Скважины выбранного блока")
        wells_layout = QVBoxLayout(wells_group)
        self.wells_table = QTableWidget(0, 10)
        self.wells_table.setHorizontalHeaderLabels(
            (
                "Скважина", "Тип", "Коллектор ВР", "Диаметр, мм",
                "Глубина, м", "Фильтр от, м", "Фильтр до, м", "Y", "X", "Z",
            )
        )
        self.wells_table.verticalHeader().setVisible(False)
        self.wells_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.wells_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.wells_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        wells_layout.addWidget(self.wells_table)
        well_actions = QHBoxLayout()
        for text, handler in (
            ("Добавить скважину", self.add_well),
            ("Массовое добавление", self.bulk_add_wells),
            ("Свойства", self.edit_well),
            ("Удалить", self.delete_well),
            ("Порядок ПР в списках", lambda: self.edit_dropdown_order("PR")),
            ("Порядок ВР в списках", lambda: self.edit_dropdown_order("VR")),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            well_actions.addWidget(button)
        well_actions.addStretch()
        wells_layout.addLayout(well_actions)
        assignment_layout.addWidget(wells_group, 1)
        self.blocks_table.itemSelectionChanged.connect(self.refresh_wells)
        block_layout.addWidget(assignment_group, 1)
        self.directory_tabs.addTab(block_page, "Блоки")

    def _reference_group(self, kind: str, title: str) -> QGroupBox:
        group = QGroupBox(title)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(5, 7, 5, 5)
        columns = 2
        table = QTableWidget(0, columns)
        table.setHorizontalHeaderLabels(("Наименование", "Блоки"))
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setMinimumHeight(155)
        table.setMaximumHeight(230)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tables[kind] = table
        layout.addWidget(table)
        buttons = QHBoxLayout()
        add = QPushButton("Добавить")
        rename = QPushButton("Изменить")
        delete = QPushButton("Удалить")
        add.clicked.connect(lambda _checked=False, value=kind: self.add_item(value))
        rename.clicked.connect(lambda _checked=False, value=kind: self.rename_item(value))
        delete.clicked.connect(lambda _checked=False, value=kind: self.delete_item(value))
        buttons.addWidget(add)
        buttons.addWidget(rename)
        buttons.addWidget(delete)
        layout.addLayout(buttons)
        return group

    def refresh(self) -> None:
        self._building = True
        try:
            self.coordinate_system.setText(self.service.get_coordinate_system())
            choices = {}
            for kind, _title in self.KINDS:
                rows = self.service.list_items(kind)
                choices[kind] = rows
                table = self.tables[kind]
                table.setRowCount(len(rows))
                for row_index, row in enumerate(rows):
                    item = QTableWidgetItem(row["name"])
                    item.setData(Qt.ItemDataRole.UserRole, row["id"])
                    table.setItem(row_index, 0, item)
                    table.setItem(
                        row_index, 1, QTableWidgetItem(row.get("block_names") or "—")
                    )

            self._tank_rows = self.service.list_tanks()
            self.tanks_table.setRowCount(len(self._tank_rows))
            for row_index, tank in enumerate(self._tank_rows):
                values = (
                    tank["name"], tank["warehouse_name"] or "Не назначено",
                    int(tank.get("calibration_points") or 0),
                    tank.get("calibration_max_cm"),
                    tank.get("calibration_max_m3"),
                )
                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if column == 0:
                        item.setData(Qt.ItemDataRole.UserRole, tank["id"])
                    self.tanks_table.setItem(row_index, column, item)

            blocks = self.service.list_blocks()
            self._block_ids = [int(row["id"]) for row in blocks]
            self.blocks_table.setRowCount(len(blocks))
            for row_index, block in enumerate(blocks):
                block_item = QTableWidgetItem(block["block_no"])
                block_item.setFlags(block_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                block_item.setData(Qt.ItemDataRole.UserRole, block["id"])
                self.blocks_table.setItem(row_index, 0, block_item)
                self.blocks_table.setCellWidget(
                    row_index, 1,
                    self._assignment_combo(choices["flank"], block.get("flank_id")),
                )
                self.blocks_table.setCellWidget(
                    row_index, 2,
                    self._assignment_combo(choices["warehouse"], block.get("acid_warehouse_id")),
                )
                self.blocks_table.setCellWidget(
                    row_index, 3,
                    self._assignment_combo(choices["cell"], block.get("vl_cell_id")),
                )
                self.blocks_table.setCellWidget(
                    row_index, 4,
                    self._assignment_combo(choices["site"], block.get("site_id")),
                )
                self.blocks_table.setItem(
                    row_index, 5,
                    QTableWidgetItem(str(int(block.get("vr_pipelines_count") or 1))),
                )
                for column, value in (
                    (6, int(block.get("well_count") or 0)),
                    (7, "задан" if block.get("shape_geojson") else "—"),
                ):
                    item = QTableWidgetItem(str(value))
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.blocks_table.setItem(row_index, column, item)
            if blocks and self.blocks_table.currentRow() < 0:
                self.blocks_table.setCurrentCell(0, 0)
        finally:
            self._building = False
        self.refresh_wells()

    @staticmethod
    def _assignment_combo(rows: list[dict], selected_id) -> QComboBox:
        combo = QComboBox()
        combo.addItem("Не назначено", None)
        selected_index = 0
        for index, row in enumerate(rows, start=1):
            combo.addItem(row["name"], row["id"])
            if row["id"] == selected_id:
                selected_index = index
        combo.setCurrentIndex(selected_index)
        combo.setMaxVisibleItems(max(10, len(rows) + 1))
        return combo

    def add_item(self, kind: str) -> None:
        name, ok = QInputDialog.getText(self, "Добавить", "Наименование:")
        if not ok:
            return
        self._run_change(lambda: self.service.add_item(kind, name))

    def _selected_block(self):
        row = self.blocks_table.currentRow()
        if row < 0 or row >= len(self._block_ids):
            QMessageBox.information(self, "Выбор", "Сначала выберите блок")
            return None
        return next(
            block for block in self.service.list_blocks()
            if block["id"] == self._block_ids[row]
        )

    def add_block(self) -> None:
        name, ok = QInputDialog.getText(
            self, "Добавить блок", "Наименование блока:"
        )
        if not ok:
            return
        count, ok = QInputDialog.getInt(
            self, "Добавить блок", "Коллекторов ВР и кислотных узлов:", 2, 1, 100
        )
        if ok:
            self._run_change(lambda: self.service.add_block(name, count))

    def rename_block(self) -> None:
        block = self._selected_block()
        if not block:
            return
        name, ok = QInputDialog.getText(
            self, "Переименовать блок", "Наименование:", text=block["block_no"]
        )
        if ok:
            self._run_change(lambda: self.service.rename_block(block["id"], name))

    def edit_block_geometry(self) -> None:
        block = self._selected_block()
        if not block:
            return
        dialog = PolygonGeometryDialog(
            block.get("shape_geojson") or "", self
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._run_change(
            lambda: self.service.update_block_geometry(
                block["id"], dialog.geometry()
            )
        )

    def delete_block(self) -> None:
        block = self._selected_block()
        if not block:
            return
        answer = QMessageBox.question(
            self, "Удалить блок",
            f"Удалить «{block['block_no']}» из действующего справочника? Архив сохранится.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._run_change(lambda: self.service.delete_block(block["id"]))

    def refresh_wells(self) -> None:
        if self._building:
            return
        row = self.blocks_table.currentRow()
        if row < 0 or row >= len(self._block_ids):
            self._well_rows = []
            self.wells_table.setRowCount(0)
            return
        self._well_rows = self.service.list_wells(self._block_ids[row])
        self.wells_table.setRowCount(len(self._well_rows))
        for row_index, well in enumerate(self._well_rows):
            values = (
                well["well_no"], "ВР" if well["mode"] == "VR" else "ПР",
                well.get("vr_pipeline_name") or "—", well.get("diameter_mm"),
                well.get("depth_m"),
                well.get("filter_from_m"), well.get("filter_to_m"),
                well.get("coord_y"), well.get("coord_x"), well.get("coord_z"),
            )
            for column, value in enumerate(values):
                self.wells_table.setItem(
                    row_index, column,
                    QTableWidgetItem("" if value is None else str(value)),
                )

    def _selected_well(self):
        row = self.wells_table.currentRow()
        if row < 0 or row >= len(self._well_rows):
            QMessageBox.information(self, "Выбор", "Сначала выберите скважину")
            return None
        return self._well_rows[row]

    def edit_dropdown_order(self, well_type: str) -> None:
        block = self._selected_block()
        if not block:
            return
        context = "dropdowns_pr" if well_type == "PR" else "dropdowns_vr"
        if edit_well_order(
            self, self.service.db, block["id"], context, well_type
        ):
            self.refresh_wells()

    def add_well(self) -> None:
        block = self._selected_block()
        if not block:
            return
        collectors = self.service.list_block_collectors(block["id"])
        dialog = WellPropertiesDialog(collectors, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            values = dialog.values()
            self.service.add_well(block["id"], **values)
        except Exception as error:
            QMessageBox.critical(self, "Ошибка", str(error))
            return
        self.refresh()
        self.data_changed.emit()

    def bulk_add_wells(self) -> None:
        dialog = BulkWellImportDialog(self.service, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.data_changed.emit()

    def edit_well(self) -> None:
        block = self._selected_block()
        well = self._selected_well()
        if not block or not well:
            return
        dialog = WellPropertiesDialog(
            self.service.list_block_collectors(block["id"]), well, self
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            values = dialog.values()
            self.service.update_well(
                well["id"], values["diameter_mm"], values["filter_from_m"],
                values["filter_to_m"], values["coord_x"], values["coord_y"],
                values["coord_z"], depth_m=values["depth_m"],
            )
        except Exception as error:
            QMessageBox.critical(self, "Ошибка", str(error))
            return
        self.refresh_wells()
        self.data_changed.emit()

    def delete_well(self) -> None:
        well = self._selected_well()
        if not well:
            return
        answer = QMessageBox.question(
            self, "Удалить скважину",
            f"Удалить «{well['well_no']}» из действующего справочника? Архив сохранится.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.service.delete_well(well["id"])
            self.refresh()
            self.data_changed.emit()

    def _selected_tank(self):
        row = self.tanks_table.currentRow()
        if row < 0 or row >= len(self._tank_rows):
            QMessageBox.information(self, "Выбор", "Сначала выберите ёмкость")
            return None
        return self._tank_rows[row]

    def _choose_warehouse(self, selected_id=None):
        warehouses = self.service.list_items("warehouse")
        if not warehouses:
            QMessageBox.warning(self, "Нет ССК", "Сначала добавьте ССК")
            return None
        names = [row["name"] for row in warehouses]
        current = next(
            (index for index, row in enumerate(warehouses) if row["id"] == selected_id),
            0,
        )
        name, ok = QInputDialog.getItem(
            self, "Выбор ССК", "ССК:", names, current, False
        )
        if not ok:
            return None
        return next(row["id"] for row in warehouses if row["name"] == name)

    def add_tank(self) -> None:
        warehouse_id = self._choose_warehouse()
        if warehouse_id is None:
            return
        name, ok = QInputDialog.getText(
            self, "Добавить ёмкость", "Наименование ёмкости:"
        )
        if not ok:
            return
        self._run_change(lambda: self.service.add_tank(name, warehouse_id))

    def rename_tank(self) -> None:
        tank = self._selected_tank()
        if not tank:
            return
        name, ok = QInputDialog.getText(
            self, "Переименовать ёмкость", "Наименование:", text=tank["name"]
        )
        if ok:
            self._run_change(lambda: self.service.rename_tank(tank["id"], name))

    def move_tank(self) -> None:
        tank = self._selected_tank()
        if not tank:
            return
        warehouse_id = self._choose_warehouse(tank["warehouse_id"])
        if warehouse_id is not None:
            self._run_change(
                lambda: self.service.move_tank(tank["id"], warehouse_id)
            )

    def edit_tank_parameters(self) -> None:
        tank = self._selected_tank()
        if not tank:
            return
        capacity, ok = QInputDialog.getDouble(
            self, "Параметры ёмкости", "Номинальный объём, м³:",
            float(tank["capacity_m3"]), 0.001, 100000, 3,
        )
        if not ok:
            return
        height, ok = QInputDialog.getInt(
            self, "Параметры ёмкости", "Высота, см:",
            int(tank["height_cm"]), 1, 100000,
        )
        if ok:
            self._run_change(
                lambda: self.service.update_tank_parameters(
                    tank["id"], capacity, height
                )
            )

    def edit_tank_calibration(self) -> None:
        tank = self._selected_tank()
        if not tank:
            return
        from core.services.acid import AcidService
        from .acid_warehouse_tab import CalibrationDialog

        CalibrationDialog(AcidService(self.service.db), [tank], self).exec()
        self.refresh()
        self.data_changed.emit()

    def delete_tank(self) -> None:
        tank = self._selected_tank()
        if not tank:
            return
        answer = QMessageBox.question(
            self, "Удалить ёмкость",
            f"Удалить «{tank['name']}» из действующего справочника? Архивные данные сохранятся.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._run_change(lambda: self.service.delete_tank(tank["id"]))

    def rename_item(self, kind: str) -> None:
        selected = self._selected_reference(kind)
        if not selected:
            return
        item_id, old_name, row = selected
        name, ok = QInputDialog.getText(
            self, "Изменить", "Наименование:", text=old_name
        )
        if not ok:
            return
        self._run_change(lambda: self.service.rename_item(kind, item_id, name))

    def edit_warehouse_parameters(self) -> None:
        selected = self._selected_reference("warehouse")
        if not selected:
            return
        warehouse_id, _name, row_index = selected
        rows = self.service.list_items("warehouse")
        warehouse = next(row for row in rows if row["id"] == warehouse_id)
        location, ok = QInputDialog.getText(
            self, "Параметры ССК", "Расположение:",
            text=warehouse.get("location") or "",
        )
        if not ok:
            return
        capacity, ok = QInputDialog.getDouble(
            self, "Параметры ССК", "Общая вместимость, м³:",
            float(warehouse.get("capacity_m3") or 600.0), 0.001, 1000000, 3,
        )
        if ok:
            self._run_change(
                lambda: self.service.update_warehouse_parameters(
                    warehouse_id, location, capacity
                )
            )

    def delete_item(self, kind: str) -> None:
        selected = self._selected_reference(kind)
        if not selected:
            return
        item_id, name, _row = selected
        answer = QMessageBox.question(
            self,
            "Удалить из справочника",
            f"Удалить «{name}»? Привязанные блоки станут неназначенными.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._run_change(lambda: self.service.delete_item(kind, item_id))

    def _selected_reference(self, kind: str):
        table = self.tables[kind]
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        if item is None:
            QMessageBox.information(self, "Выбор", "Сначала выберите строку")
            return None
        return int(item.data(Qt.ItemDataRole.UserRole)), item.text(), row

    def save_assignments(self) -> None:
        try:
            for row, block_id in enumerate(self._block_ids):
                self.service.assign_block(
                    block_id,
                    self.blocks_table.cellWidget(row, 2).currentData(),
                    self.blocks_table.cellWidget(row, 3).currentData(),
                    self.blocks_table.cellWidget(row, 4).currentData(),
                    self.blocks_table.cellWidget(row, 1).currentData(),
                )
                self.service.set_block_collector_count(
                    block_id, int(self.blocks_table.item(row, 5).text())
                )
        except Exception as error:
            QMessageBox.critical(self, "Ошибка сохранения", str(error))
            return
        self.data_changed.emit()
        QMessageBox.information(self, "Сохранено", "Назначения блоков сохранены")
        self.refresh()

    def save_coordinate_system(self) -> None:
        self.service.set_coordinate_system(self.coordinate_system.text())
        self.data_changed.emit()
        QMessageBox.information(
            self, "Сохранено", "Общая система координат сохранена"
        )

    def _run_change(self, action) -> None:
        try:
            action()
        except Exception as error:
            QMessageBox.critical(self, "Ошибка", str(error))
            return
        self.refresh()
        self.data_changed.emit()
