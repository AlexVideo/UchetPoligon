#!/usr/bin/env python3
"""
Диалог ввода данных по блоку для диспетчера
Использует UI, созданный в Qt Designer
"""

import sys
from pathlib import Path
from PyQt6.QtWidgets import QDialog, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

# Импортируем сгенерированный UI
from vvod_dannih_v_block_ui import Ui_Form

from core.db.dao import Database
from core.services import PipelineService, AcidService

class DispatcherBlockDialogNew(QDialog, Ui_Form):
    """Диалог ввода данных по блоку для диспетчера."""
    
    data_saved = pyqtSignal()  # Сигнал о сохранении данных
    
    def __init__(self, parent=None, block_id=None, date_str=None):
        super().__init__(parent)
        self.block_id = block_id
        self.date_str = date_str
        
        # Инициализируем UI
        self.setupUi(self)
        
        # Заменяем QTableView на QTableWidget для редактирования
        self.replace_table_views()
        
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
        
    def replace_table_views(self):
        """Заменяет QTableView на QTableWidget для редактирования."""
        from PyQt6.QtWidgets import QTableWidget
        
        # Создаём новые QTableWidget
        self.table_pr = QTableWidget()
        self.table_vr = QTableWidget()
        
        # Просто заменяем виджеты, сохраняя оригинальную компоновку
        # Удаляем старые виджеты из их layout
        self.verticalLayout_9.removeWidget(self.tableViewPR)
        self.verticalLayout_8.removeWidget(self.tableViewVR)
        
        # Добавляем новые виджеты в те же layout
        self.verticalLayout_9.addWidget(self.table_pr)
        self.verticalLayout_8.addWidget(self.table_vr)
        
        # Заменяем ссылки
        self.tableViewPR = self.table_pr
        self.tableViewVR = self.table_vr
        
        # Устанавливаем размеры таблиц
        self.table_pr.setMinimumHeight(200)
        self.table_vr.setMinimumHeight(200)
        
    def create_new_table_layout(self):
        """Создаёт новый layout для таблиц."""
        # Этот метод больше не нужен - возвращаемся к оригинальному layout
        pass
        
    def setup_ui(self):
        """Дополнительная настройка интерфейса."""
        # Устанавливаем заголовок
        self.setWindowTitle("Ввод данных по блоку - Диспетчер")
        
        # Настраиваем таблицы
        self.setup_table_headers()
        
        # Устанавливаем текущую дату и время
        from PyQt6.QtCore import QDate, QTime
        from datetime import datetime
        
        current_date = datetime.now()
        self.dateEdit.setDate(QDate(current_date.year, current_date.month, current_date.day))
        self.timeEdit.setTime(QTime(current_date.hour, current_date.minute))
        
        # Устанавливаем тёмную тему
        self.set_dark_theme()
        
        # Делаем окно фиксированного размера
        self.setFixedSize(1200, 900)
        

        
    def setup_table_headers(self):
        """Настраивает заголовки таблиц."""
        # Таблица ПР
        self.tableViewPR.setColumnCount(5)
        self.tableViewPR.setHorizontalHeaderLabels([
            "Скважина", "Прошлый счётчик", "Текущий счётчик", 
            "Среднесуточный дебит (м³/ч)", "Примечание"
        ])
        
        # Таблица ВР
        self.tableViewVR.setColumnCount(4)
        self.tableViewVR.setHorizontalHeaderLabels([
            "Скважина", "Приемистость (м³/ч)", "Коллектор", "Примечание"
        ])
        
        # Настройка таблиц - делаем их расширяемыми
        for table in [self.tableViewPR, self.tableViewVR]:
            header = table.horizontalHeader()
            # Убираем растягивание последней колонки
            header.setStretchLastSection(False)
            
            # Делаем все колонки расширяемыми
            for i in range(table.columnCount()):
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
            
            # Убираем горизонтальный скролл
            table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            
            # Устанавливаем минимальную ширину колонок
            table.setMinimumWidth(400)
            
            # Устанавливаем размеры строк
            table.verticalHeader().setDefaultSectionSize(30)
            table.verticalHeader().setVisible(False)  # Скрываем номера строк
                
    def setup_connections(self):
        """Настраивает связи между виджетами."""
        # Подключаем сигналы изменения данных для автоматического пересчёта
        self.tableViewPR.itemChanged.connect(self.on_pr_data_changed)
        self.tableViewVR.itemChanged.connect(self.on_vr_data_changed)
        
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
            QTableView, QTableWidget {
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
                    self.labelBlockName.setText(block['block_no'])
                    self.label_11.setText(block['flank'] or "Не указан")
                    self.label_13.setText(block['vl'] or "Не указан")
                    self.label_15.setText(block['cell'] or "Не указан")
                    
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
                    self.labelBlockName_2.setText(last_reading['reading_time'])
                    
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
                    
                    self.label_8.setText(f"{total_metals:.2f}")
                    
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
                
                self.tableViewPR.setRowCount(len(pr_wells))
                for i, well in enumerate(pr_wells):
                    self.tableViewPR.setItem(i, 0, QTableWidgetItem(well['well_no']))
                    self.tableViewPR.setItem(i, 1, QTableWidgetItem("0.00"))
                    self.tableViewPR.setItem(i, 2, QTableWidgetItem("0.00"))
                    self.tableViewPR.setItem(i, 3, QTableWidgetItem("0.00"))
                    self.tableViewPR.setItem(i, 4, QTableWidgetItem(""))
                
                # Загружаем скважины ВР
                vr_wells = con.execute("""
                    SELECT id, well_no FROM wells 
                    WHERE block_id = ? AND well_type = 'VR'
                    ORDER BY well_no
                """, (self.block_id,)).fetchall()
                
                self.tableViewVR.setRowCount(len(vr_wells))
                for i, well in enumerate(vr_wells):
                    self.tableViewVR.setItem(i, 0, QTableWidgetItem(well['well_no']))
                    self.tableViewVR.setItem(i, 1, QTableWidgetItem("0.00"))
                    self.tableViewVR.setItem(i, 2, QTableWidgetItem("Коллектор 1"))
                    self.tableViewVR.setItem(i, 3, QTableWidgetItem(""))
                    
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить данные скважин: {e}")
            
    def calculate_sums(self):
        """Рассчитывает суммы по таблицам."""
        try:
            # Сумма по ПР
            pr_sum = 0.0
            for row in range(self.tableViewPR.rowCount()):
                debit_item = self.tableViewPR.item(row, 3)
                if debit_item and debit_item.text():
                    try:
                        pr_sum += float(debit_item.text())
                    except ValueError:
                        pass
            self.label_17.setText(f"{pr_sum:.2f}")
            
            # Сумма по ВР
            vr_sum = 0.0
            for row in range(self.tableViewVR.rowCount()):
                injectivity_item = self.tableViewVR.item(row, 1)
                if injectivity_item and injectivity_item.text():
                    try:
                        vr_sum += float(injectivity_item.text())
                    except ValueError:
                        pass
            self.label_19.setText(f"{vr_sum:.2f}")
            
        except Exception as e:
            print(f"Ошибка расчёта сумм: {e}")
            
    def save_data(self):
        """Сохраняет данные в базу."""
        try:
            # TODO: Реализовать сохранение в БД
            QMessageBox.information(self, "Сохранение", "Данные сохранены успешно")
            self.data_saved.emit()
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить данные: {e}")
            
    def closeEvent(self, event):
        """Обработчик закрытия окна."""
        # TODO: Проверить, есть ли несохранённые изменения
        event.accept() 
