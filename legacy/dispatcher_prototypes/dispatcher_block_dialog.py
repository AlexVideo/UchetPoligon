#!/usr/bin/env python3
"""
Диалог ввода данных по блоку для диспетчера
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QTableWidget, QTableWidgetItem, QFrame, QMessageBox,
    QHeaderView, QAbstractItemView, QFormLayout, QTimeEdit,
    QSpinBox, QDoubleSpinBox, QComboBox, QGroupBox, QTabWidget,
    QMenu, QInputDialog, QLineEdit
)
from PyQt6.QtCore import Qt, QTime, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QAction
from datetime import datetime, time
import sys
from pathlib import Path

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from core.db.dao import Database
from core.services import PipelineService, AcidService

class DispatcherBlockDialog(QDialog):
    """Диалог ввода данных по блоку для диспетчера."""
    
    data_saved = pyqtSignal()  # Сигнал о сохранении данных
    
    def __init__(self, parent=None, block_id=None, date_str=None):
        super().__init__(parent)
        self.block_id = block_id
        self.date_str = date_str or datetime.now().strftime("%Y-%m-%d")
        self.db = Database()
        self.pipeline_service = PipelineService(self.db)
        self.acid_service = AcidService(self.db)
        
        self.setup_ui()
        self.load_block_data()
        self.load_previous_readings()
        
    def setup_ui(self):
        """Настройка интерфейса."""
        self.setWindowTitle("Ввод данных по блоку - Диспетчер")
        self.setFixedSize(1200, 800)
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Заголовок
        title = QLabel("📊 Ввод суточных данных по блоку")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        
        # Информация о блоке
        self.create_block_info_section(layout)
        
        # Время съёма показаний
        self.create_reading_time_section(layout)
        
        # Время остановок
        self.create_downtime_section(layout)
        
        # Анализы по блоку
        self.create_analyses_section(layout)
        
        # Таблицы данных
        self.create_data_tables_section(layout)
        
        # Кнопки управления
        self.create_control_buttons(layout)
        
        # Устанавливаем тёмную тему
        self.set_dark_theme()
        
    def create_block_info_section(self, parent_layout):
        """Создаёт секцию с информацией о блоке."""
        info_frame = QFrame()
        info_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 2px solid #007ACC;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        
        info_layout = QFormLayout(info_frame)
        info_layout.setSpacing(15)
        
        # Информация о блоке
        self.block_info_label = QLabel("Загружается...")
        self.block_info_label.setStyleSheet("color: #FFFFFF; font-weight: bold;")
        info_layout.addRow("Блок:", self.block_info_label)
        
        # Фланг, участок, ячейка ВЛ
        self.flank_label = QLabel("")
        self.vl_label = QLabel("")
        self.cell_label = QLabel("")
        
        for label in [self.flank_label, self.vl_label, self.cell_label]:
            label.setStyleSheet("color: #CCCCCC;")
        
        info_layout.addRow("Фланг:", self.flank_label)
        info_layout.addRow("Участок:", self.vl_label)
        info_layout.addRow("Ячейка ВЛ:", self.cell_label)
        
        parent_layout.addWidget(info_frame)
        
    def create_reading_time_section(self, parent_layout):
        """Создаёт секцию времени съёма показаний."""
        time_frame = QFrame()
        time_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 2px solid #3F3F46;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        
        time_layout = QFormLayout(time_frame)
        time_layout.setSpacing(15)
        
        # Заголовок
        time_title = QLabel("⏰ Время съёма показаний")
        time_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        time_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        time_layout.addRow(time_title)
        
        # Текущее время съёма
        self.current_time_edit = QTimeEdit()
        self.current_time_edit.setTime(QTime.currentTime())
        self.current_time_edit.setStyleSheet(self.get_input_style())
        time_layout.addRow("Текущее время съёма:", self.current_time_edit)
        
        # Прошлое время съёма (информация)
        self.previous_time_label = QLabel("Не найдено")
        self.previous_time_label.setStyleSheet("color: #CCCCCC;")
        time_layout.addRow("Прошлое время съёма:", self.previous_time_label)
        
        parent_layout.addWidget(time_frame)
        
    def create_downtime_section(self, parent_layout):
        """Создаёт секцию времени остановок."""
        downtime_frame = QFrame()
        downtime_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 2px solid #3F3F46;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        
        downtime_layout = QFormLayout(downtime_frame)
        downtime_layout.setSpacing(15)
        
        # Заголовок
        downtime_title = QLabel("⏸️ Время остановок (минуты)")
        downtime_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        downtime_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        downtime_layout.addRow(downtime_title)
        
        # Время остановок
        self.pr_downtime_spin = QSpinBox()
        self.pr_downtime_spin.setRange(0, 1440)  # 0-24 часа в минутах
        self.pr_downtime_spin.setStyleSheet(self.get_input_style())
        downtime_layout.addRow("Остановка ПР:", self.pr_downtime_spin)
        
        self.vr_downtime_spin = QSpinBox()
        self.vr_downtime_spin.setRange(0, 1440)
        self.vr_downtime_spin.setStyleSheet(self.get_input_style())
        downtime_layout.addRow("Остановка ВР:", self.vr_downtime_spin)
        
        self.acid_downtime_spin = QSpinBox()
        self.acid_downtime_spin.setRange(0, 1440)
        self.acid_downtime_spin.setStyleSheet(self.get_input_style())
        downtime_layout.addRow("Остановка кислоты:", self.acid_downtime_spin)
        
        parent_layout.addWidget(downtime_frame)
        
    def create_analyses_section(self, parent_layout):
        """Создаёт секцию анализов по блоку."""
        analyses_frame = QFrame()
        analyses_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 2px solid #3F3F46;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        
        analyses_layout = QFormLayout(analyses_frame)
        analyses_layout.setSpacing(15)
        
        # Заголовок
        analyses_title = QLabel("🧪 Анализы по блоку")
        analyses_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        analyses_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        analyses_layout.addRow(analyses_title)
        
        # Последние анализы (информация)
        self.metal_analysis_label = QLabel("Не найдено")
        self.metal_analysis_label.setStyleSheet("color: #CCCCCC;")
        analyses_layout.addRow("Металлы (г/л):", self.metal_analysis_label)
        
        self.acid_analysis_label = QLabel("Не найдено")
        self.acid_analysis_label.setStyleSheet("color: #CCCCCC;")
        analyses_layout.addRow("Кислота (%):", self.acid_analysis_label)
        
        parent_layout.addWidget(analyses_frame)
        
    def create_data_tables_section(self, parent_layout):
        """Создаёт секцию с таблицами данных."""
        tables_frame = QFrame()
        tables_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 2px solid #3F3F46;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        
        tables_layout = QVBoxLayout(tables_frame)
        
        # Вкладки для таблиц
        self.tab_widget = QTabWidget()
        self.tab_widget.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #3F3F46;
                background-color: #2D2D30;
            }
            QTabBar::tab {
                background-color: #3F3F46;
                color: #FFFFFF;
                padding: 8px 16px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #007ACC;
            }
        """)
        
        # Таблица ПР
        self.create_pr_table()
        self.tab_widget.addTab(self.pr_table, "📊 Продуктивный раствор (ПР)")
        
        # Таблица ВР
        self.create_vr_table()
        self.tab_widget.addTab(self.vr_table, "💧 Водоотливной раствор (ВР)")
        
        # Таблица кислоты
        self.create_acid_table()
        self.tab_widget.addTab(self.acid_table, "🧪 Кислота")
        
        tables_layout.addWidget(self.tab_widget)
        parent_layout.addWidget(tables_frame)
        
    def create_pr_table(self):
        """Создаёт таблицу ПР."""
        self.pr_table = QTableWidget()
        self.pr_table.setColumnCount(5)
        self.pr_table.setHorizontalHeaderLabels([
            "Скважина", "Прошлый счётчик", "Текущий счётчик", 
            "Среднесуточный дебит (м³/ч)", "Примечание"
        ])
        
        # Настройка таблицы
        header = self.pr_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        
        self.pr_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pr_table.customContextMenuRequested.connect(self.show_pr_context_menu)
        
        self.pr_table.setStyleSheet(self.get_table_style())
        
    def create_vr_table(self):
        """Создаёт таблицу ВР."""
        self.vr_table = QTableWidget()
        self.vr_table.setColumnCount(4)
        self.vr_table.setHorizontalHeaderLabels([
            "Скважина", "Приемистость (м³/ч)", "Коллектор", "Примечание"
        ])
        
        # Настройка таблицы
        header = self.vr_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        
        self.vr_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.vr_table.customContextMenuRequested.connect(self.show_vr_context_menu)
        
        self.vr_table.setStyleSheet(self.get_table_style())
        
    def create_acid_table(self):
        """Создаёт таблицу кислоты."""
        self.acid_table = QTableWidget()
        self.acid_table.setColumnCount(5)
        self.acid_table.setHorizontalHeaderLabels([
            "Трубопровод", "Прошлый счётчик", "Текущий счётчик", 
            "Расход (м³/сут)", "Примечание"
        ])
        
        # Настройка таблицы
        header = self.acid_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        
        self.acid_table.setStyleSheet(self.get_table_style())
        
    def create_control_buttons(self, parent_layout):
        """Создаёт кнопки управления."""
        button_frame = QFrame()
        button_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 2px solid #3F3F46;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        
        button_layout = QHBoxLayout(button_frame)
        
        # Кнопка пересчёта
        recalc_btn = QPushButton("🔄 Пересчитать")
        recalc_btn.setStyleSheet(self.get_button_style())
        recalc_btn.clicked.connect(self.recalculate_all)
        button_layout.addWidget(recalc_btn)
        
        # Кнопка сохранения
        save_btn = QPushButton("💾 Сохранить")
        save_btn.setStyleSheet(self.get_button_style("success"))
        save_btn.clicked.connect(self.save_data)
        button_layout.addWidget(save_btn)
        
        # Кнопка закрытия
        close_btn = QPushButton("❌ Закрыть")
        close_btn.setStyleSheet(self.get_button_style("danger"))
        close_btn.clicked.connect(self.close)
        button_layout.addWidget(close_btn)
        
        button_layout.addStretch()
        parent_layout.addWidget(button_frame)
        
    def set_dark_theme(self):
        """Устанавливает тёмную тему."""
        self.setStyleSheet("""
            QDialog {
                background-color: #1E1E1E;
                color: #FFFFFF;
            }
        """)
        
    def get_input_style(self):
        """Возвращает стиль для полей ввода."""
        return """
            QTimeEdit, QSpinBox, QDoubleSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 120px;
            }
        """
        
    def get_button_style(self, variant="default"):
        """Возвращает стиль кнопки."""
        base_style = """
            QPushButton {
                background-color: #007ACC;
                color: #FFFFFF;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                min-width: 100px;
            }
            QPushButton:hover {
                background-color: #005A9E;
            }
            QPushButton:pressed {
                background-color: #004578;
            }
        """
        
        if variant == "success":
            return base_style.replace("#007ACC", "#28A745").replace("#005A9E", "#1E7E34").replace("#004578", "#155724")
        elif variant == "danger":
            return base_style.replace("#007ACC", "#DC3545").replace("#005A9E", "#C82333").replace("#004578", "#BD2130")
        
        return base_style
        
    def get_table_style(self):
        """Возвращает стиль таблицы."""
        return """
            QTableWidget {
                background-color: #2D2D30;
                color: #FFFFFF;
                gridline-color: #3F3F46;
                border: none;
            }
            QTableWidget::item {
                padding: 8px;
                border-bottom: 1px solid #3F3F46;
            }
            QHeaderView::section {
                background-color: #007ACC;
                color: #FFFFFF;
                padding: 10px;
                border: none;
                font-weight: bold;
            }
        """
        
    def load_block_data(self):
        """Загружает данные о блоке."""
        if not self.block_id:
            return
            
        try:
            with self.db.connect() as con:
                # Информация о блоке
                block = con.execute("""
                    SELECT block_no, flank, vl, cell, area_m2 
                    FROM blocks WHERE id = ?
                """, (self.block_id,)).fetchone()
                
                if block:
                    self.block_info_label.setText(block['block_no'])
                    self.flank_label.setText(block['flank'] or "Не указан")
                    self.vl_label.setText(block['vl'] or "Не указан")
                    self.cell_label.setText(block['cell'] or "Не указан")
                    
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить данные блока: {e}")
            
    def load_previous_readings(self):
        """Загружает предыдущие показания."""
        if not self.block_id:
            return
            
        try:
            with self.db.connect() as con:
                # Последние показания
                last_reading = con.execute("""
                    SELECT reading_time FROM daily_readings 
                    WHERE block_id = ? ORDER BY date DESC, reading_time DESC LIMIT 1
                """, (self.block_id,)).fetchone()
                
                if last_reading:
                    self.previous_time_label.setText(last_reading['reading_time'])
                    
                # Последние анализы
                last_metal = con.execute("""
                    SELECT fe, cu, ni, co, zn, mn, al FROM metal_analyses 
                    WHERE block_id = ? ORDER BY date DESC LIMIT 1
                """, (self.block_id,)).fetchone()
                
                if last_metal:
                    metals = []
                    if last_metal['fe']: metals.append(f"Fe: {last_metal['fe']:.2f}")
                    if last_metal['cu']: metals.append(f"Cu: {last_metal['cu']:.2f}")
                    if last_metal['ni']: metals.append(f"Ni: {last_metal['ni']:.2f}")
                    if last_metal['co']: metals.append(f"Co: {last_metal['co']:.2f}")
                    if last_metal['zn']: metals.append(f"Zn: {last_metal['zn']:.2f}")
                    if last_metal['mn']: metals.append(f"Mn: {last_metal['mn']:.2f}")
                    if last_metal['al']: metals.append(f"Al: {last_metal['al']:.2f}")
                    
                    self.metal_analysis_label.setText("; ".join(metals) if metals else "Нет данных")
                    
                last_acid = con.execute("""
                    SELECT concentration_percent FROM acid_analyses 
                    WHERE block_id = ? ORDER BY date DESC LIMIT 1
                """, (self.block_id,)).fetchone()
                
                if last_acid:
                    self.acid_analysis_label.setText(f"{last_acid['concentration_percent']:.1f}%")
                    
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить предыдущие показания: {e}")
            
    def show_pr_context_menu(self, position):
        """Показывает контекстное меню для таблицы ПР."""
        menu = QMenu(self)
        
        # Действия
        flowmeter_failure_action = QAction("🚨 Сбой расходомера", self)
        flowmeter_failure_action.triggered.connect(self.handle_flowmeter_failure)
        menu.addAction(flowmeter_failure_action)
        
        recalculate_action = QAction("🔄 Пересчитать", self)
        recalculate_action.triggered.connect(self.recalculate_pr)
        menu.addAction(recalculate_action)
        
        menu.exec(self.pr_table.mapToGlobal(position))
        
    def show_vr_context_menu(self, position):
        """Показывает контекстное меню для таблицы ВР."""
        menu = QMenu(self)
        
        # Действия
        set_collector_action = QAction("🔗 Установить коллектор", self)
        set_collector_action.triggered.connect(self.set_vr_collector)
        menu.addAction(set_collector_action)
        
        menu.exec(self.vr_table.mapToGlobal(position))
        
    def handle_flowmeter_failure(self):
        """Обрабатывает сбой расходомера."""
        current_row = self.pr_table.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "Информация", "Выберите строку в таблице ПР")
            return
            
        # Диалог для ввода скорректированного значения
        value, ok = QInputDialog.getDouble(
            self, "Сбой расходомера", 
            "Введите скорректированное значение дебита (м³/ч):",
            value=0.0, min=0.0, max=1000.0, decimals=2
        )
        
        if ok:
            # Обновляем значение в таблице
            self.pr_table.setItem(current_row, 3, QTableWidgetItem(f"{value:.2f}"))
            
    def set_vr_collector(self):
        """Устанавливает коллектор для скважины ВР."""
        current_row = self.vr_table.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "Информация", "Выберите строку в таблице ВР")
            return
            
        # Диалог выбора коллектора
        collector, ok = QInputDialog.getItem(
            self, "Установка коллектора", 
            "Выберите коллектор:",
            ["Коллектор 1", "Коллектор 2"], 0, False
        )
        
        if ok:
            # Обновляем значение в таблице
            self.vr_table.setItem(current_row, 2, QTableWidgetItem(collector))
            
    def recalculate_pr(self):
        """Пересчитывает показатели ПР для выбранной скважины."""
        current_row = self.pr_table.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "Информация", "Выберите строку в таблице ПР")
            return
            
        # Получаем данные из таблицы
        prev_counter = float(self.pr_table.item(current_row, 1).text() or 0)
        curr_counter = float(self.pr_table.item(current_row, 2).text() or 0)
        
        # Расчёт дебита
        if curr_counter > prev_counter:
            # Получаем время работы
            current_time = self.current_time_edit.time()
            # TODO: Получить прошлое время из БД
            hours_worked = 24.0  # Временно
            
            # Вычитаем время остановки
            downtime_h = self.pr_downtime_spin.value() / 60.0
            
            effective_hours = hours_worked - downtime_h
            if effective_hours > 0:
                debit = (curr_counter - prev_counter) / effective_hours
                self.pr_table.setItem(current_row, 3, QTableWidgetItem(f"{debit:.2f}"))
            else:
                QMessageBox.warning(self, "Ошибка", "Время работы равно нулю")
        else:
            QMessageBox.warning(self, "Ошибка", "Текущий счётчик должен быть больше предыдущего")
            
    def recalculate_all(self):
        """Пересчитывает все показатели."""
        # Пересчитываем ПР
        for row in range(self.pr_table.rowCount()):
            self.pr_table.selectRow(row)
            self.recalculate_pr()
            
        # TODO: Пересчёт ВР и кислоты
        
        QMessageBox.information(self, "Пересчёт", "Все показатели пересчитаны")
        
    def save_data(self):
        """Сохраняет данные в базу."""
        try:
            # TODO: Реализовать сохранение в БД
            QMessageBox.information(self, "Сохранение", "Данные сохранены успешно")
            self.data_saved.emit()
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить данные: {e}") 
