from __future__ import annotations

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QColorDialog,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ui.qt.theme import (
    DEFAULT_BUTTON_COLOR,
    apply_button_color,
    saved_button_color,
    set_saved_button_color,
)


class InterfaceSettingsDialog(QDialog):
    """Временные настройки внешнего вида обычных кнопок."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки интерфейса")
        self.resize(520, 245)
        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Цвет применяется ко всем обычным кнопкам. Оттенки наведения "
            "и нажатия рассчитываются автоматически."
        ))
        form = QFormLayout()
        color_row = QHBoxLayout()
        self.color_edit = QLineEdit(saved_button_color())
        self.color_edit.setMaxLength(7)
        self.color_edit.textChanged.connect(self.update_preview)
        color_row.addWidget(self.color_edit, 1)
        choose = QPushButton("Выбрать цвет")
        choose.clicked.connect(self.choose_color)
        color_row.addWidget(choose)
        form.addRow("Основной цвет:", color_row)
        root.addLayout(form)
        self.preview = QPushButton("Пример обычной кнопки")
        self.preview.setMinimumHeight(38)
        root.addWidget(self.preview)
        root.addStretch()
        actions = QHBoxLayout()
        reset = QPushButton("Стандартный серо-синий")
        reset.clicked.connect(
            lambda: self.color_edit.setText(DEFAULT_BUTTON_COLOR)
        )
        actions.addWidget(reset)
        actions.addStretch()
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Сохранить")
        save.clicked.connect(self.save)
        actions.addWidget(cancel)
        actions.addWidget(save)
        root.addLayout(actions)
        self.update_preview()

    def choose_color(self) -> None:
        initial = QColor(self.color_edit.text())
        color = QColorDialog.getColor(
            initial if initial.isValid() else QColor(DEFAULT_BUTTON_COLOR),
            self,
            "Цвет обычных кнопок",
        )
        if color.isValid():
            self.color_edit.setText(color.name().upper())

    def update_preview(self) -> None:
        color = QColor(self.color_edit.text())
        if not color.isValid():
            self.preview.setStyleSheet("")
            self.preview.setText("Введите цвет в формате #RRGGBB")
            return
        hover = color.lighter(116)
        pressed = color.darker(118)
        border = color.lighter(130)
        self.preview.setText("Пример обычной кнопки")
        self.preview.setStyleSheet(
            "QPushButton {"
            f"background:{color.name()};border:1px solid {border.name()};"
            "color:#FFFFFF;border-radius:4px;padding:6px 12px;"
            "}"
            f"QPushButton:hover {{ background:{hover.name()}; }}"
            f"QPushButton:pressed {{ background:{pressed.name()}; }}"
        )

    def save(self) -> None:
        try:
            color = set_saved_button_color(self.color_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Цвет кнопок", str(exc))
            return
        app = QApplication.instance()
        if app is not None:
            apply_button_color(app, color)
        self.accept()
