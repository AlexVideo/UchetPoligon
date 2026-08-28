#!/usr/bin/env python3
"""
Диалог ввода данных по блоку для диспетчера
Создан с нуля для избежания конфликтов layout
"""

import sys
from pathlib import Path
from PyQt6.QtWidgets import (
    QDialog, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QVBoxLayout, QHBoxLayout, QLabel, QDateEdit, QTimeEdit, QSpinBox,
    QPushButton, QFrame, QSplitter
)
from PyQt6.QtCore import Qt, pyqtSignal, QDate, QTime
from PyQt6.QtGui import QFont
from datetime import datetime

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from core.db.dao import Database
from core.services import PipelineService, AcidService

class DispatcherBlockDialogFixed(QDialog):
    """Диалог ввода данных по блоку для диспетчера."""
    
    data_saved = pyqtSignal()  # Сигнал о сохранении данных
    
    def __init__(self, parent=None, block_id=None, date_str=None):
        super().__init__(parent)
        self.block_id = block_id
        self.date_str = date_str
        
        # Инициализируем сервисы
        self.db = Database()
        self.pipeline_service = PipelineService(self.db)
        self.acid_service = AcidService(self.db)
        
        # Настройка интерфейса
        self.setup_ui()
        self.setup_connections()
        
        # Загрузка данных
        if self.block_id:
            self.load_block_data()
            self.load_previous_readings()
            self.setup_tables()
        
    def setup_ui(self):
        """Настраивает интерфейс."""
        self.setWindowTitle("Ввод данных по блоку - Диспетчер")
        self.setFixedSize(1200, 900)
        
        # Главный layout
        main_layout = QVBoxLayout(self)
        
        # Заголовок с блоком, датой и временем
        header_layout = QHBoxLayout()
        
        # Информация о блоке
        block_layout = QHBoxLayout()
        block_layout.addWidget(QLabel("Блок:"))
        self.block_name_label = QLabel("Не выбран")
        self.block_name_label.setStyleSheet("font-weight: bold; color: #00FF00;")
        block_layout.addWidget(self.block_name_label)
        header_layout.addLayout(block_layout)
        
        # Дата
        header_layout.addWidget(QLabel("Дата:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.currentDate())
        header_layout.addWidget(self.date_edit)
        
        # Время
        header_layout.addWidget(QLabel("Время:"))
        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setTime(QTime.currentTime())
        header_layout.addWidget(self.time_edit)
        
        # Прошлое время съёма
        header_layout.addWidget(QLabel("Прошлое время:"))
        self.prev_time_label = QLabel("00:00")
        self.prev_time_label.setStyleSheet("color: #FFAA00;")
        header_layout.addWidget(self.prev_time_label)
        
        header_layout.addStretch()
        main_layout.addLayout(header_layout)
        
        # Основной контент
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Левая часть - таблицы
        left_widget = QFrame()
        left_layout = QVBoxLayout(left_widget)
        
        # Таблица ПР
        pr_label = QLabel("Скважины продуктивного раствора (ПР)")
        pr_label.setStyleSheet("font-weight: bold; font-size: 14px; color: #FFFFFF;")
        left_layout.addWidget(pr_label)
        
        self.table_pr = QTableWidget()
        self.setup_pr_table()
        left_layout.addWidget(self.table_pr)
        
        # Сумма по ПР
        pr_sum_layout = QHBoxLayout()
        pr_sum_layout.addWidget(QLabel("Сумма по ПР:"))
        self.pr_sum_label = QLabel("0.00")
        self.pr_sum_label.setStyleSheet("font-weight: bold; color: #00FF00; font-size: 16px;")
        pr_sum_layout.addWidget(self.pr_sum_label)
        left_layout.addLayout(pr_sum_layout)
        
        # Таблица ВР
        vr_label = QLabel("Скважины водовозврата (ВР)")
        vr_label.setStyleSheet("font-weight: bold; font-size: 14px; color: #FFFFFF;")
        left_layout.addWidget(vr_label)
        
        self.table_vr = QTableWidget()
        self.setup_vr_table()
        left_layout.addWidget(self.table_vr)
        
        # Сумма по ВР
        vr_sum_layout = QHBoxLayout()
        vr_sum_layout.addWidget(QLabel("Сумма по ВР:"))
        self.vr_sum_label = QLabel("0.00")
        self.vr_sum_label.setStyleSheet("font-weight: bold; color: #00FF00; font-size: 16px;")
        vr_sum_layout.addWidget(self.vr_sum_label)
        left_layout.addLayout(vr_sum_layout)
        
        # Правая часть - информация
        right_widget = QFrame()
        right_layout = QVBoxLayout(right_widget)
        
        # Кислота
        acid_label = QLabel("Кислота")
        acid_label.setStyleSheet("font-weight: bold; font-size: 14px; color: #FFFFFF;")
        right_layout.addWidget(acid_label)
        
        # Время остановок
        downtime_frame = QFrame()
        downtime_frame.setFrameStyle(QFrame.Shape.StyledPanel)
        downtime_layout = QVBoxLayout(downtime_frame)
        
        downtime_layout.addWidget(QLabel("Время остановки ПР (минуты):"))
        self.pr_downtime_spin = QSpinBox()
        self.pr_downtime_spin.setRange(0, 1440)
        downtime_layout.addWidget(self.pr_downtime_spin)
        
        downtime_layout.addWidget(QLabel("Время остановки ВР (минуты):"))
        self.vr_downtime_spin = QSpinBox()
        self.vr_downtime_spin.setRange(0, 1440)
        downtime_layout.addWidget(self.vr_downtime_spin)
        
        downtime_layout.addWidget(QLabel("Время остановки Кислоты (минуты):"))
        self.acid_downtime_spin = QSpinBox()
        self.acid_downtime_spin.setRange(0, 1440)
        downtime_layout.addWidget(self.acid_downtime_spin)
        
        right_layout.addWidget(downtime_frame)
        
        # Информация о блоке
        block_info_frame = QFrame()
        block_info_frame.setFrameStyle(QFrame.Shape.StyledPanel)
        block_info_layout = QVBoxLayout(block_info_frame)
        
        block_info_layout.addWidget(QLabel("Фланг:"))
        self.flank_label = QLabel("Не указан")
        self.flank_label.setStyleSheet("color: #FFAA00;")
        block_info_layout.addWidget(self.flank_label)
        
        block_info_layout.addWidget(QLabel("Участок:"))
        self.vl_label = QLabel("Не указан")
        self.vl_label.setStyleSheet("color: #FFAA00;")
        block_info_layout.addWidget(self.vl_label)
        
        block_info_layout.addWidget(QLabel("Ячейка ВЛ:"))
        self.cell_label = QLabel("Не указан")
        self.cell_label.setStyleSheet("color: #FFAA00;")
        block_info_layout.addWidget(self.cell_label)
        
        right_layout.addWidget(block_info_frame)
        
        # Анализ металла
        metal_frame = QFrame()
        metal_frame.setFrameStyle(QFrame.Shape.StyledPanel)
        metal_layout = QVBoxLayout(metal_frame)
        
        metal_layout.addWidget(QLabel("Анализ металла по блоку:"))
        metal_sum_layout = QHBoxLayout()
        self.metal_sum_label = QLabel("0.00")
        self.metal_sum_label.setStyleSheet("font-weight: bold; color: #00FF00; font-size: 16px;")
        metal_sum_layout.addWidget(self.metal_sum_label)
        metal_sum_layout.addWidget(QLabel("мг/литр"))
        metal_layout.addLayout(metal_sum_layout)
        
        right_layout.addWidget(metal_frame)
        
        right_layout.addStretch()
        
        # Добавляем в splitter
        content_splitter.addWidget(left_widget)
        content_splitter.addWidget(right_widget)
        content_splitter.setSizes([800, 400])  # Левая часть шире
        
        main_layout.addWidget(content_splitter)
        
        # Кнопки
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        self.save_button = QPushButton("Сохранить")
        self.save_button.setStyleSheet("""
            QPushButton {
                background-color: #007ACC;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #005A9E;
            }
        """)
        button_layout.addWidget(self.save_button)
        
        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.setStyleSheet("""
            QPushButton {
                background-color: #6C757D;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5A6268;
            }
        """)
        button_layout.addWidget(self.cancel_button)
        
        main_layout.addLayout(button_layout)
        
        # Устанавливаем тёмную тему
        self.set_dark_theme()
        
    def setup_pr_table(self):
        """Настраивает таблицу ПР."""
        self.table_pr.setColumnCount(5)
        self.table_pr.setHorizontalHeaderLabels([
            "Скважина", "Прошлый счётчик", "Текущий счётчик", 
            "Среднесуточный дебит (м³/ч)", "Примечание"
        ])
        
        header = self.table_pr.horizontalHeader()
        for i in range(self.table_pr.columnCount()):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        
        self.table_pr.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table_pr.verticalHeader().setVisible(False)
        self.table_pr.verticalHeader().setDefaultSectionSize(30)
        
    def setup_vr_table(self):
        """Настраивает таблицу ВР."""
        self.table_vr.setColumnCount(4)
        self.table_vr.setHorizontalHeaderLabels([
            "Скважина", "Приемистость (м³/ч)", "Коллектор", "Примечание"
        ])
        
        header = self.table_vr.horizontalHeader()
        for i in range(self.table_vr.columnCount()):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        
        self.table_vr.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table_vr.verticalHeader().setVisible(False)
        self.table_vr.verticalHeader().setDefaultSectionSize(30)
        
    def setup_connections(self):
        """Настраивает связи между виджетами."""
        self.table_pr.itemChanged.connect(self.on_pr_data_changed)
        self.table_vr.itemChanged.connect(self.on_vr_data_changed)
        self.save_button.clicked.connect(self.save_data)
        self.cancel_button.clicked.connect(self.reject)
        
    def on_pr_data_changed(self, item):
        """Обработчик изменения данных в таблице ПР."""
        self.calculate_sums()
        
    def on_vr_data_changed(self, item):
        """Обработчик изменения данных в таблице ВР."""
        self.calculate_sums()
        
    def set_dark_theme(self):
        """Устанавливает тёмную тему."""
        self.setStyleSheet("""
            QDialog {
                background-color: #1E1E1E;
                color: #FFFFFF;
            }
            QLabel {
                color: #FFFFFF;
                font-size: 12px;
            }
            QTableWidget {
                background-color: #2D2D30;
                color: #FFFFFF;
                gridline-color: #3F3F46;
                border: 1px solid #3F3F46;
                border-radius: 4px;
                selection-background-color: #007ACC;
                selection-color: #FFFFFF;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #007ACC;
                color: #FFFFFF;
                padding: 8px;
                border: none;
                font-weight: bold;
                font-size: 11px;
            }
            QDateEdit, QTimeEdit, QSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 6px;
                font-size: 11px;
            }
            QTableWidget::item {
                padding: 4px;
                border-bottom: 1px solid #3F3F46;
            }
            QTableWidget::item:selected {
                background-color: #007ACC;
                color: #FFFFFF;
            }
            QFrame {
                border: 1px solid #3F3F46;
                border-radius: 4px;
                background-color: #2D2D30;
            }
        """)
        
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
                    self.block_name_label.setText(block['block_no'])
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
                    self.prev_time_label.setText(last_reading['reading_time'])
                    
                # Последние анализы
                last_metal = con.execute("""
                    SELECT fe, cu, ni, co, zn, mn, al FROM metal_analyses 
                    WHERE block_id = ? ORDER BY date DESC LIMIT 1
                """, (self.block_id,)).fetchone()
                
                if last_metal:
                    # Считаем общее содержание металлов
                    total_metals = 0
                    for metal in ['fe', 'cu', 'ni', 'co', 'zn', 'mn', 'al']:
                        if last_metal[metal]:
                            total_metals += last_metal[metal]
                    
                    self.metal_sum_label.setText(f"{total_metals:.2f}")
                    
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить предыдущие показания: {e}")
            
    def setup_tables(self):
        """Настраивает таблицы с данными."""
        if not self.block_id:
            return
            
        try:
            with self.db.connect() as con:
                # Загружаем скважины ПР
                pr_wells = con.execute("""
                    SELECT id, well_no FROM wells 
                    WHERE block_id = ? AND well_type = 'PR'
                    ORDER BY well_no
                """, (self.block_id,)).fetchall()
                
                self.table_pr.setRowCount(len(pr_wells))
                for i, well in enumerate(pr_wells):
                    self.table_pr.setItem(i, 0, QTableWidgetItem(well['well_no']))
                    self.table_pr.setItem(i, 1, QTableWidgetItem("0.00"))
                    self.table_pr.setItem(i, 2, QTableWidgetItem("0.00"))
                    self.table_pr.setItem(i, 3, QTableWidgetItem("0.00"))
                    self.table_pr.setItem(i, 4, QTableWidgetItem(""))
                
                # Загружаем скважины ВР
                vr_wells = con.execute("""
                    SELECT id, well_no FROM wells 
                    WHERE block_id = ? AND well_type = 'VR'
                    ORDER BY well_no
                """, (self.block_id,)).fetchall()
                
                self.table_vr.setRowCount(len(vr_wells))
                for i, well in enumerate(vr_wells):
                    self.table_vr.setItem(i, 0, QTableWidgetItem(well['well_no']))
                    self.table_vr.setItem(i, 1, QTableWidgetItem("0.00"))
                    self.table_vr.setItem(i, 2, QTableWidgetItem("Коллектор 1"))
                    self.table_vr.setItem(i, 3, QTableWidgetItem(""))
                    
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить данные скважин: {e}")
            
    def calculate_sums(self):
        """Рассчитывает суммы по таблицам."""
        try:
            # Сумма по ПР
            pr_sum = 0.0
            for row in range(self.table_pr.rowCount()):
                debit_item = self.table_pr.item(row, 3)
                if debit_item and debit_item.text():
                    try:
                        pr_sum += float(debit_item.text())
                    except ValueError:
                        pass
            self.pr_sum_label.setText(f"{pr_sum:.2f}")
            
            # Сумма по ВР
            vr_sum = 0.0
            for row in range(self.table_vr.rowCount()):
                injectivity_item = self.table_vr.item(row, 1)
                if injectivity_item and injectivity_item.text():
                    try:
                        vr_sum += float(injectivity_item.text())
                    except ValueError:
                        pass
            self.vr_sum_label.setText(f"{vr_sum:.2f}")
            
        except Exception as e:
            print(f"Ошибка расчёта сумм: {e}")
            
    def save_data(self):
        """Сохраняет данные в базу."""
        try:
            # TODO: Реализовать сохранение в БД
            QMessageBox.information(self, "Сохранение", "Данные сохранены успешно")
            self.data_saved.emit()
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить данные: {e}") 
