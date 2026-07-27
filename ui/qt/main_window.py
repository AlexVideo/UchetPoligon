from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QTabWidget, QTabBar, QLabel, QPushButton, QFrame, QApplication, QMenu
)
from PyQt6.QtCore import Qt, QSize, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
import sys
from pathlib import Path

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.db.dao import Database
from core.paths import resource_path
from core.services import PipelineService, AcidService, ReadingsService, ModeService
from core.version import __version__

class CustomTitleBar(QWidget):
    """Кастомный заголовок окна."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self._drag_offset = None
        self.setFixedHeight(40)
        self.setup_ui()
        
    def setup_ui(self):
        """Настройка интерфейса заголовка."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        
        # Логотип и название
        logo_layout = QHBoxLayout()
        logo_label = QLabel("🏭")
        logo_label.setFont(QFont("Segoe UI", 16))
        logo_label.setStyleSheet("color: #FFFFFF;")
        
        title_label = QLabel(f"Учёт Полигон {__version__}")
        title_label.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title_label.setStyleSheet("color: #FFFFFF;")
        
        logo_layout.addWidget(logo_label)
        logo_layout.addWidget(title_label)

        # Постоянная рабочая навигация прямо в верхней панели.
        self.navigation_tabs = QTabBar()
        self.navigation_tabs.setDrawBase(False)
        self.navigation_tabs.setExpanding(False)
        for title in ("Главная", "Ввод по блокам", "ССК", "РВР"):
            self.navigation_tabs.addTab(title)
        self.navigation_tabs.currentChanged.connect(
            lambda index: self.parent.open_primary_tab(index)
        )
        self.navigation_tabs.setStyleSheet("""
            QTabBar { border: none; background: transparent; }
            QTabBar::tab {
                background: #2D2D30;
                color: #FFFFFF;
                border: 1px solid #454545;
                border-bottom: none;
                padding: 7px 18px;
                margin-left: 3px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected { background: palette(button); }
            QTabBar::tab:hover:!selected { background: #3F3F46; }
        """)
        
        # Кнопки управления окном
        button_layout = QHBoxLayout()
        button_layout.setSpacing(8)
        
        # Кнопка меню
        self.menu_btn = self.create_title_button("assets/icons/menu_24dp_FFFFFF_FILL0_wght400_GRAD0_opsz24.svg", "Меню")
        self.menu_btn.clicked.connect(self.show_menu)
        
        # Кнопка сворачивания
        minimize_btn = self.create_title_button("assets/icons/minimize_24dp_FFFFFF_FILL0_wght400_GRAD0_opsz24.svg", "Свернуть")
        minimize_btn.clicked.connect(self.parent.showMinimized)
        
        # Кнопка развертывания
        self.maximize_btn = self.create_title_button(
            "assets/icons/fullscreen_24dp_FFFFFF_FILL0_wght400_GRAD0_opsz24.svg",
            "Развернуть",
        )
        self.maximize_btn.clicked.connect(self.toggle_maximized)
        
        # Кнопка закрытия
        close_btn = self.create_title_button("assets/icons/close_24dp_FFFFFF_FILL0_wght400_GRAD0_opsz24.svg", "Закрыть")
        close_btn.clicked.connect(self.parent.close)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 4px;
                padding: 4px;
            }
            QPushButton:hover {
                background-color: #E81123;
            }
        """)
        
        button_layout.addWidget(self.menu_btn)
        button_layout.addWidget(minimize_btn)
        button_layout.addWidget(self.maximize_btn)
        button_layout.addWidget(close_btn)
        
        layout.addLayout(logo_layout)
        layout.addSpacing(10)
        layout.addWidget(self.navigation_tabs)
        layout.addStretch()
        layout.addLayout(button_layout)
        
        # Стили для заголовка
        self.setStyleSheet("""
            QWidget {
                background-color: #2D2D30;
                border-bottom: 1px solid #3F3F46;
            }
        """)
    
    def create_title_button(self, icon_path: str, tooltip: str) -> QPushButton:
        """Создаёт кнопку заголовка."""
        btn = QPushButton()
        btn.setFixedSize(24, 24)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        
        # Загружаем SVG иконку
        icon_path = resource_path(icon_path)
        if icon_path.exists():
            btn.setIcon(QIcon(str(icon_path)))
        
        btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 4px;
                padding: 4px;
            }
            QPushButton:hover {
                background-color: #3F3F46;
            }
        """)
        
        return btn
    
    def show_menu(self):
        """Показывает меню приложения."""
        self.parent.show_navigation_menu(
            self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft())
        )
    
    def toggle_maximized(self):
        """Обычное Windows-переключение «развернуть/восстановить»."""
        self.parent.toggle_maximized()

    def update_window_state(self) -> None:
        self.maximize_btn.setToolTip(
            "Восстановить" if self.parent.isMaximized() else "Развернуть"
        )

    def _over_interactive_control(self, point) -> bool:
        child = self.childAt(point)
        while child is not None and child is not self:
            if isinstance(child, (QPushButton, QTabBar)):
                return True
            child = child.parentWidget()
        return False

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and not self._over_interactive_control(event.position().toPoint())
        ):
            window_handle = self.parent.windowHandle()
            if window_handle is not None and window_handle.startSystemMove():
                event.accept()
                return
            if not self.parent.isMaximized():
                self._drag_offset = (
                    event.globalPosition().toPoint()
                    - self.parent.frameGeometry().topLeft()
                )
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and not self.parent.isMaximized()
        ):
            self.parent.move(
                event.globalPosition().toPoint() - self._drag_offset
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and not self._over_interactive_control(event.position().toPoint())
        ):
            self.parent.toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

class MainWindow(QMainWindow):
    """Главное окно приложения."""
    
    def __init__(self):
        super().__init__()
        self.setup_window()
        self.load_data()  # Сначала загружаем данные
        self.setup_ui()   # Потом создаём UI
        
    def setup_window(self):
        """Настройка окна."""
        self.setWindowTitle(
            f"Учёт Полигон {__version__} — оперативная суточная сводка"
        )
        self.setMinimumSize(1200, 800)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        
        # Устанавливаем тёмную тему
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1E1E1E;
                color: #FFFFFF;
            }
            QTabWidget::pane {
                border: 1px solid #3F3F46;
                background-color: #252526;
            }
            QTabBar::tab {
                background-color: #2D2D30;
                color: #FFFFFF;
                padding: 8px 16px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background-color: palette(button);
            }
            QTabBar::tab:hover {
                background-color: #3F3F46;
            }
            QLabel {
                color: #FFFFFF;
            }
            QComboBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 4px 8px;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #FFFFFF;
            }
            QTreeWidget {
                background-color: #252526;
                color: #FFFFFF;
                border: 1px solid #3F3F46;
                border-radius: 4px;
            }
            QTreeWidget::item {
                padding: 4px;
            }
            QTreeWidget::item:selected {
                background-color: #007ACC;
            }
            QTreeWidget::item:hover {
                background-color: #3F3F46;
            }
            QHeaderView::section {
                background-color: #2D2D30;
                color: #FFFFFF;
                padding: 8px;
                border: none;
                border-right: 1px solid #3F3F46;
                border-bottom: 1px solid #3F3F46;
            }
            QTextEdit {
                background-color: #252526;
                color: #FFFFFF;
                border: 1px solid #3F3F46;
                border-radius: 4px;
                padding: 8px;
            }
            QFrame {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 4px;
            }
        """)
    
    def setup_ui(self):
        """Настройка интерфейса."""
        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Основной layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Кастомный заголовок
        self.title_bar = CustomTitleBar(self)
        main_layout.addWidget(self.title_bar)
        
        # Вкладки
        self.tab_widget = QTabWidget()
        self.tab_widget.tabBar().hide()
        main_layout.addWidget(self.tab_widget)
        
        # Создаём вкладки
        self.dashboard_tab = self.create_dashboard_tab()
        self.daily_input_tab = self.create_daily_input_tab()
        self.acid_warehouse_tab = self.create_acid_warehouse_tab()
        self.rvr_tab = self.create_rvr_tab()
        self.analyses_tab = self.create_analyses_tab()
        self.map_tab = self.create_map_tab()
        self.balance_tab = self.create_balance_tab()
        self.diagnostics_tab = self.create_diagnostics_tab()
        self.block_overview_tab = self.create_block_overview_tab()
        self.wells_tab = self.create_wells_tab()
        self.reports_tab = self.create_reports_tab()
        self.structure_settings_tab = self.create_structure_settings_tab()
        self.regulations_tab = self.create_regulations_tab()
        # В рабочей панели всегда видны четыре основных раздела. Остальные
        # страницы доступны из меню приложения и не перегружают навигацию.
        for index in range(4, self.tab_widget.count()):
            self.tab_widget.setTabVisible(index, False)
        
        # Детальные окна открываются только из отчёта или меню.
        self.dashboard_tab.open_block_requested.connect(self.open_block_day)
        self.dashboard_tab.open_warehouse_requested.connect(self.open_warehouse_day)
        self.daily_input_tab.back_requested.connect(
            lambda: self.tab_widget.setCurrentIndex(0)
        )
        self.daily_input_tab.data_changed.connect(self.dashboard_tab.refresh_data)
        self.acid_warehouse_tab.data_changed.connect(self.daily_input_tab.refresh)
        self.acid_warehouse_tab.data_changed.connect(self.dashboard_tab.refresh_data)
        self.rvr_tab.data_changed.connect(self.dashboard_tab.refresh_data)
        self.rvr_tab.data_changed.connect(self.block_overview_tab.refresh)
        self.analyses_tab.data_changed.connect(self.dashboard_tab.refresh_data)
        self.analyses_tab.data_changed.connect(self.block_overview_tab.refresh)
        self.structure_settings_tab.data_changed.connect(self.dashboard_tab.reload_structure)
        self.structure_settings_tab.data_changed.connect(self.acid_warehouse_tab.refresh)
        self.structure_settings_tab.data_changed.connect(self.daily_input_tab.refresh)
        self.structure_settings_tab.data_changed.connect(self.analyses_tab.reload_structure)
        self.structure_settings_tab.data_changed.connect(self.map_tab.refresh)
        self.structure_settings_tab.data_changed.connect(self.balance_tab.reload)
        self.structure_settings_tab.data_changed.connect(self.diagnostics_tab.reload)
        self.structure_settings_tab.data_changed.connect(self.block_overview_tab.reload_structure)
        self.structure_settings_tab.data_changed.connect(self.regulations_tab.reload_structure)
        self.regulations_tab.data_changed.connect(self.dashboard_tab.refresh_data)
        self.regulations_tab.data_changed.connect(self.daily_input_tab.refresh)
        self.tab_widget.currentChanged.connect(self._sync_primary_navigation)

    def open_primary_tab(self, index: int) -> None:
        if 0 <= index < 4 and hasattr(self, "tab_widget"):
            self.navigate_to(index)

    def navigate_to(self, index: int) -> None:
        if (
            self.tab_widget.currentIndex() == 1
            and index != 1
            and getattr(self.daily_input_tab, "_dirty", False)
        ):
            self.daily_input_tab.save_draft(notify=False, refresh_after=False)
        self.tab_widget.setCurrentIndex(index)
        if hasattr(self, "rvr_tab") and self.tab_widget.widget(index) is self.rvr_tab:
            self.rvr_tab.reload_all()
        if hasattr(self, "block_overview_tab") and self.tab_widget.widget(index) is self.block_overview_tab:
            self.block_overview_tab.refresh()
        if hasattr(self, "balance_tab") and self.tab_widget.widget(index) is self.balance_tab:
            self.balance_tab.reload()
        if hasattr(self, "diagnostics_tab") and self.tab_widget.widget(index) is self.diagnostics_tab:
            self.diagnostics_tab.reload()

    def _sync_primary_navigation(self, index: int) -> None:
        if 0 <= index < 4:
            tabs = self.title_bar.navigation_tabs
            tabs.blockSignals(True)
            tabs.setCurrentIndex(index)
            tabs.blockSignals(False)

    def show_navigation_menu(self, position):
        menu = QMenu(self)
        groups = (
            (
                "ОПЕРАТИВНАЯ РАБОТА",
                (
                    (0, "Суточная сводка"),
                    (1, "Ввод/просмотр по блоку"),
                    (2, "Склад серной кислоты"),
                    (3, "Ремонтно-восстановительные работы"),
                    (4, "Анализы раствора ПР"),
                ),
            ),
            (
                "АНАЛИЗ И РАСЧЁТЫ",
                (
                    (5, "Карта блоков и скважин"),
                    (6, "Баланс добычного полигона"),
                    (7, "Диагностика и рекомендации РВР"),
                    (8, "Обзор блоков за всё время"),
                ),
            ),
            (
                "ОТЧЁТЫ И СПРАВОЧНИКИ",
                (
                    (9, "Подключения скважин к коллекторам"),
                    (10, "Отчёты и экспорт"),
                    (11, "Справочники: ССК, ёмкости, ВЛ и участки"),
                    (12, "Регламенты"),
                ),
            ),
        )
        for group_title, entries in groups:
            menu.addSection(group_title)
            for index, title in entries:
                action = menu.addAction(title)
                action.triggered.connect(
                    lambda _checked=False, target=index: self.navigate_to(target)
                )
        menu.addSeparator()
        interface_action = menu.addAction("Настройки интерфейса…")
        interface_action.triggered.connect(self.open_interface_settings)
        menu.exec(position)

    def open_interface_settings(self) -> None:
        from .dialogs.interface_settings_dialog import InterfaceSettingsDialog

        InterfaceSettingsDialog(self).exec()

    def open_block_day(self, block_id: int, day: str):
        self.daily_input_tab.set_context(block_id, day)
        self.navigate_to(1)

    def open_warehouse_day(self, warehouse_id, day: str):
        self.acid_warehouse_tab.set_context(warehouse_id, day)
        self.navigate_to(2)
    
    def create_dashboard_tab(self):
        """Вкладка главного экрана."""
        from .main_dashboard import MainDashboard
        dashboard_tab = MainDashboard(self.db)
        self.tab_widget.addTab(dashboard_tab, "Главная")
        return dashboard_tab
    
    def create_daily_input_tab(self):
        """Рабочее место ввода фактов по блоку."""
        from .tabs.daily_input_tab import DailyInputTab
        tab = DailyInputTab(self.db)
        self.tab_widget.addTab(tab, "Ввод по блокам")
        return tab

    def create_acid_warehouse_tab(self):
        """Складской учёт кислоты — единственная точка ручного ввода."""
        from .tabs.acid_warehouse_tab import AcidWarehouseTab
        tab = AcidWarehouseTab(self.db)
        self.tab_widget.addTab(tab, "ССК")
        return tab

    def create_rvr_tab(self):
        """Отдельный суточный ввод, журнал и справочник РВР."""
        from .tabs.rvr_tab import RvrTab
        tab = RvrTab(self.db)
        self.tab_widget.addTab(tab, "РВР")
        return tab

    def create_analyses_tab(self):
        """История анализов металла по блокам и скважинам ПР."""
        from .tabs.analyses_tab import AnalysesTab
        tab = AnalysesTab(self.db)
        self.tab_widget.addTab(tab, "🧪 Анализы ПР")
        return tab
    
    def create_wells_tab(self):
        """Вкладка управления скважинами."""
        from .tabs.wells_tab import WellsTab
        wells_tab = WellsTab(self.db)
        self.tab_widget.addTab(wells_tab, "🕳️ Скважины")
        return wells_tab

    def create_map_tab(self):
        """Интерактивная схема блоков и скважин по координатам."""
        from .tabs.map_tab import MapTab
        tab = MapTab(self.db)
        self.tab_widget.addTab(tab, "Карта")
        return tab

    def create_balance_tab(self):
        """Девять сценариев баланса откачных и закачных скважин."""
        from .tabs.balance_tab import BalanceTab
        tab = BalanceTab(self.db)
        self.tab_widget.addTab(tab, "Баланс полигона")
        return tab

    def create_diagnostics_tab(self):
        """Диагностика обеспеченности ПР и расчёт приоритета РВР."""
        from .tabs.diagnostics_tab import DiagnosticsTab
        tab = DiagnosticsTab(self.db)
        self.tab_widget.addTab(tab, "Диагностика РВР")
        return tab

    def create_block_overview_tab(self):
        """Накопительная сводка по выбранному блоку за весь период."""
        from .tabs.block_overview_tab import BlockOverviewTab
        tab = BlockOverviewTab(self.db)
        self.tab_widget.addTab(tab, "Обзор блоков")
        return tab
    
    def create_reports_tab(self):
        """Вкладка отчётов."""
        from .tabs.reports_tab import ReportsTab
        reports_tab = ReportsTab(self.db)
        self.tab_widget.addTab(reports_tab, "📋 Отчёты")
        return reports_tab

    def create_structure_settings_tab(self):
        """Справочники ССК, ячеек ВЛ, участков и назначения блоков."""
        from .tabs.structure_settings_tab import StructureSettingsTab
        tab = StructureSettingsTab(self.db)
        self.tab_widget.addTab(tab, "⚙ Структура")
        return tab

    def create_regulations_tab(self):
        """Исторические нормативы ВР, ПР и кислотности."""
        from .tabs.regulations_tab import RegulationsTab
        tab = RegulationsTab(self.db)
        self.tab_widget.addTab(tab, "📐 Регламенты")
        return tab
    
    def load_data(self):
        """Загрузка данных."""
        try:
            # Инициализация сервисов
            self.db = Database()
            self.pipeline_service = PipelineService(self.db)
            self.acid_service = AcidService(self.db)
            self.readings_service = ReadingsService(self.db)
            self.mode_service = ModeService(self.db)
            
            print("Данные загружены успешно")
            
        except Exception as e:
            print(f"Ошибка загрузки данных: {e}")
    
    def keyPressEvent(self, event):
        """Обработка нажатий клавиш."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
        else:
            super().keyPressEvent(event)
    
    def toggle_fullscreen(self):
        """Полноэкранный режим только по F11."""
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def toggle_maximized(self):
        """Обычное разворачивание с сохранением панели задач Windows."""
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event):
        super().changeEvent(event)
        if hasattr(self, "title_bar"):
            self.title_bar.update_window_state()

def main():
    """Главная функция."""
    app = QApplication(sys.argv)
    from .theme import apply_dark_theme

    apply_dark_theme(app)
    app.setApplicationName("Учёт Полигон")
    app.setApplicationVersion(__version__)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main() 
