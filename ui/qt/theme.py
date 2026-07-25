from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QSettings, QTimer, Qt
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication, QAbstractScrollArea, QComboBox


DEFAULT_BUTTON_COLOR = "#4B5D68"


DARK_STYLESHEET = """
QWidget {
    color: #F2F2F2;
}
QMainWindow, QDialog {
    background-color: #1E1E1E;
    color: #F2F2F2;
}
QLabel, QCheckBox, QRadioButton, QGroupBox {
    color: #F2F2F2;
}
QGroupBox {
    border: 1px solid #454545;
    border-radius: 5px;
    margin-top: 10px;
    padding-top: 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}
QLineEdit, QTextEdit, QPlainTextEdit,
QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit,
QComboBox {
    background-color: #303033;
    color: #F2F2F2;
    border: 1px solid #5A5A5A;
    border-radius: 4px;
    padding: 5px 7px;
    selection-background-color: #0E639C;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus,
QTimeEdit:focus, QDateTimeEdit:focus, QComboBox:focus {
    border-color: #3A96DD;
}
QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled, QDateEdit:disabled,
QTimeEdit:disabled, QComboBox:disabled {
    background-color: #262628;
    color: #9A9A9A;
}
QComboBox QAbstractItemView {
    background-color: #303033;
    color: #F2F2F2;
    border: 1px solid #5A5A5A;
    selection-background-color: #0E639C;
    selection-color: #FFFFFF;
    outline: 0;
}
QComboBox QAbstractItemView::item {
    min-height: 26px;
    padding: 4px 8px;
}
QTableView, QTableWidget, QTreeView, QTreeWidget,
QListView, QListWidget {
    background-color: #232323;
    alternate-background-color: #292929;
    color: #F2F2F2;
    gridline-color: #454545;
    border: 1px solid #454545;
    selection-background-color: #0E639C;
    selection-color: #FFFFFF;
    outline: 0;
}
QTableView::item, QTableWidget::item,
QTreeView::item, QTreeWidget::item,
QListView::item, QListWidget::item {
    color: #F2F2F2;
    background-color: transparent;
    padding: 3px;
}
QTableView::item:selected, QTableWidget::item:selected,
QTreeView::item:selected, QTreeWidget::item:selected,
QListView::item:selected, QListWidget::item:selected {
    color: #FFFFFF;
    background-color: #0E639C;
}
QTableView::item:disabled, QTableWidget::item:disabled,
QTreeView::item:disabled, QTreeWidget::item:disabled {
    color: #A0A0A0;
}
QHeaderView::section {
    background-color: #2D2D30;
    color: #F2F2F2;
    border: 0;
    border-right: 1px solid #454545;
    border-bottom: 1px solid #454545;
    padding: 6px;
    font-weight: 600;
}
QTableCornerButton::section {
    background-color: #2D2D30;
    border: 0;
    border-right: 1px solid #454545;
    border-bottom: 1px solid #454545;
}
QPushButton {
    background-color: __BUTTON__;
    color: #FFFFFF;
    border: 1px solid __BUTTON_BORDER__;
    border-radius: 4px;
    padding: 6px 12px;
}
QPushButton:hover { background-color: __BUTTON_HOVER__; }
QPushButton:pressed { background-color: __BUTTON_PRESSED__; }
QPushButton:disabled {
    background-color: #343434;
    color: #A0A0A0;
    border-color: #454545;
}
QMenu, QMenuBar {
    background-color: #252526;
    color: #F2F2F2;
}
QMenu::item:selected, QMenuBar::item:selected {
    background-color: __BUTTON__;
    color: #FFFFFF;
}
QTabBar::tab:selected {
    background-color: __BUTTON__;
    color: #FFFFFF;
}
QToolTip {
    background-color: #333337;
    color: #FFFFFF;
    border: 1px solid #707070;
    padding: 4px;
}
#TimePickerButton {
    background: #3F454F;
    color: #EEF1F4;
    border: 1px solid #59616D;
    border-radius: 4px;
    min-width: 64px;
    min-height: 28px;
    padding: 3px 12px;
    font-size: 14px;
    font-weight: 600;
}
#TimePickerButton:hover {
    background: #454B56;
    border-color: #7A8492;
}
#TimePickerButton:disabled {
    color: #8A919C;
    background: #353A42;
}
#MechanicalTimePopup, #MechanicalTimeRow {
    background: #3A4049;
    border: 1px solid #59616D;
}
#MechanicalTimeRow { border: none; }
#MechanicalTimeButton {
    background: #3F454F;
    color: #EEF1F4;
    border: 1px solid #59616D;
}
#MechanicalTimeColon {
    color: #E4E7EB;
    background: transparent;
    font-size: 22px;
    font-weight: 700;
}
#MechanicalTimeEdit {
    background: #3F454F;
    color: #EEF1F4;
    border: 1px solid #59616D;
    border-radius: 0;
    padding: 4px;
    font-size: 14px;
}
QCalendarWidget QWidget {
    background-color: #252526;
    color: #F2F2F2;
}
QCalendarWidget QAbstractItemView:enabled {
    background-color: #252526;
    color: #F2F2F2;
    selection-background-color: #0E639C;
    selection-color: #FFFFFF;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: #252526;
    border: none;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #5A5A5A;
    border-radius: 4px;
    min-height: 24px;
    min-width: 24px;
}
QScrollBar::handle:hover { background: #707070; }
"""


def interface_settings() -> QSettings:
    return QSettings("UchetPoligon", "Interface")


def saved_button_color() -> str:
    value = str(
        interface_settings().value("button_color", DEFAULT_BUTTON_COLOR)
    ).strip()
    color = QColor(value)
    return color.name().upper() if color.isValid() else DEFAULT_BUTTON_COLOR


def set_saved_button_color(color_text: str) -> str:
    color = QColor(color_text)
    if not color.isValid():
        raise ValueError("Цвет кнопок должен быть указан в формате #RRGGBB")
    normalized = color.name().upper()
    settings = interface_settings()
    settings.setValue("button_color", normalized)
    settings.sync()
    return normalized


def stylesheet_for_button_color(color_text: str) -> str:
    base = QColor(color_text)
    if not base.isValid():
        base = QColor(DEFAULT_BUTTON_COLOR)
    hover = base.lighter(116)
    pressed = base.darker(118)
    border = base.lighter(130)
    return (
        DARK_STYLESHEET
        .replace("__BUTTON__", base.name())
        .replace("__BUTTON_HOVER__", hover.name())
        .replace("__BUTTON_PRESSED__", pressed.name())
        .replace("__BUTTON_BORDER__", border.name())
    )


def apply_button_color(app: QApplication, color_text: str | None = None) -> None:
    color = color_text or saved_button_color()
    app.setStyleSheet(stylesheet_for_button_color(color))
    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Button, QColor(color))
    app.setPalette(palette)


def configure_combo_popup(combo: QComboBox) -> None:
    """Size a combo popup for its rows instead of showing a one-row scroller."""
    count = combo.count()
    if count <= 0:
        return
    maximum_rows = 30
    visible_rows = min(count, maximum_rows)
    combo.setMaxVisibleItems(visible_rows)
    view = combo.view()
    row_height = max(
        [view.sizeHintForRow(index) for index in range(min(count, 10))] + [28]
    )
    desired_height = visible_rows * row_height + 2
    view.setMinimumHeight(desired_height)
    view.setMaximumHeight(desired_height)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.setVerticalScrollBarPolicy(
        Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        if count <= maximum_rows
        else Qt.ScrollBarPolicy.ScrollBarAsNeeded
    )


class _ComboPopupManager(QObject):
    """Apply popup sizing to every current and future combo in the application."""

    def eventFilter(self, watched, event):
        if isinstance(watched, QComboBox):
            if event.type() == QEvent.Type.Wheel and not watched.view().isVisible():
                # Закрытый список нельзя менять случайным вращением колеса.
                # Передаём колесо ближайшей таблице/области прокрутки, чтобы
                # пользователь продолжал прокручивать страницу как ожидал.
                parent = watched.parentWidget()
                while parent is not None and not isinstance(parent, QAbstractScrollArea):
                    parent = parent.parentWidget()
                if parent is not None:
                    QApplication.sendEvent(parent.viewport(), event)
                return True
            if event.type() in (
                QEvent.Type.Show,
                QEvent.Type.MouseButtonPress,
                QEvent.Type.KeyPress,
            ):
                configure_combo_popup(watched)
                if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress):
                    QTimer.singleShot(0, lambda combo=watched: self._resize_visible_popup(combo))
        return False

    @staticmethod
    def _resize_visible_popup(combo: QComboBox) -> None:
        if not combo or combo.count() <= 0:
            return
        configure_combo_popup(combo)
        view = combo.view()
        popup = view.window()
        if popup and popup.isVisible():
            popup.resize(max(popup.width(), combo.width()), view.maximumHeight() + 2)


def apply_dark_theme(app: QApplication) -> None:
    """Apply one accessible dark palette to every Qt window and dialog."""
    app.setStyle("Fusion")
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#1E1E1E",
        QPalette.ColorRole.WindowText: "#F2F2F2",
        QPalette.ColorRole.Base: "#232323",
        QPalette.ColorRole.AlternateBase: "#292929",
        QPalette.ColorRole.ToolTipBase: "#333337",
        QPalette.ColorRole.ToolTipText: "#FFFFFF",
        QPalette.ColorRole.Text: "#F2F2F2",
        QPalette.ColorRole.Button: "#2D2D30",
        QPalette.ColorRole.ButtonText: "#F2F2F2",
        QPalette.ColorRole.BrightText: "#FFFFFF",
        QPalette.ColorRole.Highlight: "#0E639C",
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.PlaceholderText: "#A0A0A0",
        QPalette.ColorRole.Link: "#4FC1FF",
        QPalette.ColorRole.LinkVisited: "#C586C0",
    }
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    palette.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.Text,
        QColor("#A0A0A0"),
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.WindowText,
        QColor("#A0A0A0"),
    )
    app.setPalette(palette)
    apply_button_color(app)
    manager = _ComboPopupManager(app)
    app.installEventFilter(manager)
    app._combo_popup_manager = manager
