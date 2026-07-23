from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)


class ColorButton(QPushButton):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = color
        self.clicked.connect(self.choose)
        self._update_style()

    def choose(self):
        selected = QColorDialog.getColor(QColor(self.color), self, "Цвет строки заголовка")
        if selected.isValid():
            self.color = selected.name()
            self._update_style()

    def set_color(self, color: str):
        self.color = color
        self._update_style()

    def _update_style(self):
        self.setText(self.color)
        self.setStyleSheet(
            f"QPushButton {{ background:{self.color}; color:#FFFFFF; padding:4px; }}"
        )


class BlockOverviewSettingsDialog(QDialog):
    def __init__(self, service, context: str, parent=None):
        super().__init__(parent)
        self.service = service
        self.context = context
        self.settings = service.grid_settings(context)
        self.setWindowTitle(f"Настройка заголовка — {context}")
        self.resize(900, 410)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.width_spin = QSpinBox()
        self.width_spin.setRange(36, 240)
        self.width_spin.setSuffix(" px")
        self.width_spin.setValue(self.settings["column_width"])
        form.addRow("Ширина столбцов скважин:", self.width_spin)
        self.data_font_spin = QSpinBox()
        self.data_font_spin.setRange(6, 24)
        self.data_font_spin.setValue(self.settings["data_font_size"])
        form.addRow("Размер шрифта данных:", self.data_font_spin)
        layout.addLayout(form)
        layout.addWidget(QLabel(
            "Для каждой строки можно независимо выбрать видимость, ориентацию, шрифт и цвет."
        ))
        self.table = QTableWidget(len(self.settings["rows"]), 6)
        self.table.setHorizontalHeaderLabels(
            ("Показывать", "Строка", "Ориентация", "Шрифт", "Цвет", "↶")
        )
        self.table.horizontalHeaderItem(5).setToolTip("Вернуть стандартный цвет")
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        for column in (0, 2, 3, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(5, 46)
        for row_index, row in enumerate(self.settings["rows"]):
            visible = QCheckBox()
            visible.setChecked(row["visible"])
            holder = QWidget()
            holder_layout = QVBoxLayout(holder)
            holder_layout.setContentsMargins(0, 0, 0, 0)
            holder_layout.addWidget(visible)
            self.table.setCellWidget(row_index, 0, holder)
            name = QTableWidgetItem(row["label"])
            name.setData(256, row["row_key"])
            self.table.setItem(row_index, 1, name)
            orientation = QComboBox()
            orientation.addItem("Горизонтально", "horizontal")
            orientation.addItem("Вертикально", "vertical")
            orientation.setCurrentIndex(max(0, orientation.findData(row["orientation"])))
            self.table.setCellWidget(row_index, 2, orientation)
            font_size = QSpinBox()
            font_size.setRange(6, 24)
            font_size.setValue(row["font_size"])
            self.table.setCellWidget(row_index, 3, font_size)
            color_button = ColorButton(row["color"])
            color_button.setMinimumWidth(92)
            self.table.setCellWidget(row_index, 4, color_button)
            reset_button = QToolButton()
            reset_button.setText("↶")
            reset_button.setToolTip("Вернуть стандартный цвет")
            reset_button.setAccessibleName("Вернуть стандартный цвет")
            reset_button.setFixedSize(30, 24)
            reset_button.setStyleSheet(
                "QToolButton { background:#34363A; border:1px solid #55585E; "
                "border-radius:4px; font-size:16px; font-weight:700; }"
                "QToolButton:hover { background:#087DBD; border-color:#21A5EA; }"
                "QToolButton:pressed { background:#056493; }"
            )
            reset_button.clicked.connect(
                lambda _checked=False, button=color_button,
                color=row["default_color"]: button.set_color(color)
            )
            reset_holder = QWidget()
            reset_layout = QHBoxLayout(reset_holder)
            reset_layout.setContentsMargins(0, 0, 0, 0)
            reset_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            reset_layout.addWidget(reset_button)
            self.table.setCellWidget(row_index, 5, reset_holder)
        layout.addWidget(self.table)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        rows = []
        for index in range(self.table.rowCount()):
            visible_holder = self.table.cellWidget(index, 0)
            visible = visible_holder.findChild(QCheckBox).isChecked()
            rows.append({
                "row_key": self.table.item(index, 1).data(256),
                "visible": visible,
                "orientation": self.table.cellWidget(index, 2).currentData(),
                "font_size": self.table.cellWidget(index, 3).value(),
                "color": self.table.cellWidget(index, 4).color,
            })
        try:
            self.service.save_grid_settings(
                self.context, self.width_spin.value(), rows,
                self.data_font_spin.value(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Настройка заголовка", str(error))
            return
        self.accept()
