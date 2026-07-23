from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QComboBox, QTableWidget, QTableWidgetItem, QFrame, QMessageBox,
    QInputDialog, QLineEdit, QDateEdit, QSpinBox, QDoubleSpinBox,
    QHeaderView, QAbstractItemView, QDialog, QFormLayout, QDialogButtonBox
)
from PyQt6.QtCore import Qt, QDate, pyqtSignal
from PyQt6.QtGui import QBrush, QFont, QColor
import sys
from pathlib import Path
from datetime import datetime, date

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from core.db.dao import Database
from core.services import PipelineService, AcidService

class AcidReadingDialog(QDialog):
    """Диалог ввода показаний счётчика кислоты."""
    
    def __init__(self, parent=None, acid_pipeline_id=None, pipeline_name="", date_str=""):
        super().__init__(parent)
        self.acid_pipeline_id = acid_pipeline_id
        self.pipeline_name = pipeline_name
        self.date_str = date_str
        self.setup_ui()
        
    def setup_ui(self):
        """Настройка интерфейса диалога."""
        self.setWindowTitle(f"Показания счётчика - {self.pipeline_name}")
        self.setFixedSize(400, 300)
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        
        # Заголовок
        title = QLabel(f"📊 Показания счётчика {self.pipeline_name}")
        title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title.setStyleSheet("color: #FFFFFF; margin-bottom: 15px;")
        layout.addWidget(title)
        
        # Форма
        form_layout = QFormLayout()
        form_layout.setSpacing(15)
        
        # Дата
        self.date_edit = QDateEdit()
        self.date_edit.setDate(QDate.fromString(self.date_str, "yyyy-MM-dd"))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setStyleSheet("""
            QDateEdit {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 150px;
            }
        """)
        form_layout.addRow("Дата:", self.date_edit)
        
        # Предыдущие показания
        self.prev_counter = QDoubleSpinBox()
        self.prev_counter.setRange(0, 999999.99)
        self.prev_counter.setDecimals(2)
        self.prev_counter.setSuffix(" м³")
        self.prev_counter.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 150px;
            }
        """)
        form_layout.addRow("Предыдущие показания:", self.prev_counter)
        
        # Текущие показания
        self.curr_counter = QDoubleSpinBox()
        self.curr_counter.setRange(0, 999999.99)
        self.curr_counter.setDecimals(2)
        self.curr_counter.setSuffix(" м³")
        self.curr_counter.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 150px;
            }
        """)
        form_layout.addRow("Текущие показания:", self.curr_counter)
        
        # Часы работы
        self.hours = QDoubleSpinBox()
        self.hours.setRange(0, 24.0)
        self.hours.setDecimals(1)
        self.hours.setSuffix(" ч")
        self.hours.setValue(24.0)
        self.hours.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 150px;
            }
        """)
        form_layout.addRow("Часы работы:", self.hours)
        
        # Часы простоя
        self.downtime = QDoubleSpinBox()
        self.downtime.setRange(0, 24.0)
        self.downtime.setDecimals(1)
        self.downtime.setSuffix(" ч")
        self.downtime.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 150px;
            }
        """)
        form_layout.addRow("Часы простоя:", self.downtime)
        
        # Примечание
        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("Введите примечание...")
        self.note_edit.setStyleSheet("""
            QLineEdit {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                min-width: 150px;
            }
        """)
        form_layout.addRow("Примечание:", self.note_edit)
        
        layout.addLayout(form_layout)
        
        # Кнопки
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        button_box.setStyleSheet("""
            QPushButton {
                background-color: #007ACC;
                color: #FFFFFF;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #005A9E;
            }
            QPushButton:pressed {
                background-color: #004578;
            }
        """)
        layout.addWidget(button_box)
        
        # Подключаем валидацию
        self.curr_counter.valueChanged.connect(self.validate_counters)
        self.prev_counter.valueChanged.connect(self.validate_counters)
        
    def validate_counters(self):
        """Валидация показаний счётчиков."""
        prev = self.prev_counter.value()
        curr = self.curr_counter.value()
        
        if curr < prev:
            self.curr_counter.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: #3F3F46;
                    color: #FF6B6B;
                    border: 2px solid #FF6B6B;
                    border-radius: 4px;
                    padding: 8px;
                    min-width: 150px;
                }
            """)
        else:
            self.curr_counter.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: #3F3F46;
                    color: #FFFFFF;
                    border: 1px solid #5A5A5A;
                    border-radius: 4px;
                    padding: 8px;
                    min-width: 150px;
                }
            """)
    
    def get_data(self):
        """Возвращает данные диалога."""
        return {
            'date': self.date_edit.date().toString("yyyy-MM-dd"),
            'prev_counter': self.prev_counter.value(),
            'curr_counter': self.curr_counter.value(),
            'hours': self.hours.value(),
            'downtime': self.downtime.value(),
            'note': self.note_edit.text()
        }

class ReadingsTab(QWidget):
    """Вкладка показаний для диспетчера."""
    
    def __init__(self, db=None):
        super().__init__()
        self.db = db if db else Database()
        self.pipeline_service = PipelineService(self.db)
        self.acid_service = AcidService(self.db)
        self.current_block_id = None
        self.current_date = date.today().strftime("%Y-%m-%d")
        self.setup_ui()
        self.load_blocks()
        
    def setup_ui(self):
        """Настройка интерфейса."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)
        
        # Заголовок
        title = QLabel("📊 Суточные показания счётчиков кислоты")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        layout.addWidget(title)
        
        # Панель выбора блока и даты
        control_frame = QFrame()
        control_frame.setStyleSheet("""
            QFrame {
                background-color: #2D2D30;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        
        control_layout = QHBoxLayout(control_frame)
        control_layout.setSpacing(15)
        
        # Выбор блока
        block_label = QLabel("Блок:")
        block_label.setStyleSheet("color: #FFFFFF; font-weight: bold;")
        
        self.block_combo = QComboBox()
        self.block_combo.setMinimumWidth(200)
        self.block_combo.currentTextChanged.connect(self.on_block_changed)
        
        # Выбор даты
        date_label = QLabel("Дата:")
        date_label.setStyleSheet("color: #FFFFFF; font-weight: bold;")
        
        self.date_edit = QDateEdit()
        self.date_edit.setDate(QDate.fromString(self.current_date, "yyyy-MM-dd"))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.dateChanged.connect(self.on_date_changed)
        
        # Кнопки
        refresh_btn = QPushButton("🔄 Обновить")
        refresh_btn.clicked.connect(self.refresh_data)
        
        add_reading_btn = QPushButton("➕ Добавить показания")
        add_reading_btn.clicked.connect(self.add_reading)
        
        control_layout.addWidget(block_label)
        control_layout.addWidget(self.block_combo)
        control_layout.addWidget(date_label)
        control_layout.addWidget(self.date_edit)
        control_layout.addWidget(refresh_btn)
        control_layout.addWidget(add_reading_btn)
        control_layout.addStretch()
        
        layout.addWidget(control_frame)
        
        # Таблица показаний
        readings_frame = QFrame()
        readings_frame.setStyleSheet("""
            QFrame {
                background-color: #2D2D30;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        
        readings_layout = QVBoxLayout(readings_frame)
        
        # Заголовок таблицы
        table_title = QLabel("📋 Показания счётчиков")
        table_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        table_title.setStyleSheet("color: #FFFFFF; margin-bottom: 10px;")
        readings_layout.addWidget(table_title)
        
        # Таблица
        self.readings_table = QTableWidget()
        self.readings_table.setColumnCount(8)
        self.readings_table.setHorizontalHeaderLabels([
            "ID", "Трубопровод", "Предыдущие", "Текущие", "Объём (м³)", "Часы", "Простой", "Статус"
        ])
        
        # Настройка таблицы
        header = self.readings_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # ID
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # Трубопровод
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents) # Предыдущие
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents) # Текущие
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents) # Объём
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents) # Часы
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents) # Простой
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents) # Статус
        
        self.readings_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.readings_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        
        readings_layout.addWidget(self.readings_table)
        
        # Кнопки управления показаниями
        btn_frame = QFrame()
        btn_frame.setStyleSheet("""
            QFrame {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        btn_layout = QHBoxLayout(btn_frame)
        btn_layout.setSpacing(10)
        
        edit_btn = QPushButton("✏️ Редактировать")
        edit_btn.clicked.connect(self.edit_reading)
        
        delete_btn = QPushButton("🗑️ Удалить")
        delete_btn.clicked.connect(self.delete_reading)
        
        validate_btn = QPushButton("✅ Валидировать")
        validate_btn.clicked.connect(self.validate_reading)
        
        # Новые кнопки для жизненного цикла
        create_summary_btn = QPushButton("📋 Создать сводку")
        create_summary_btn.clicked.connect(self.create_daily_summary)
        
        approve_summary_btn = QPushButton("🎯 Утвердить отчёт")
        approve_summary_btn.clicked.connect(self.approve_daily_summary)
        
        btn_layout.addWidget(edit_btn)
        btn_layout.addWidget(delete_btn)
        btn_layout.addWidget(validate_btn)
        btn_layout.addWidget(create_summary_btn)
        btn_layout.addWidget(approve_summary_btn)
        btn_layout.addStretch()
        
        readings_layout.addWidget(btn_frame)
        layout.addWidget(readings_frame)
        
        # Информационная панель
        info_frame = QFrame()
        info_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        info_layout = QHBoxLayout(info_frame)
        
        self.info_label = QLabel("Выберите блок и дату для просмотра показаний")
        self.info_label.setStyleSheet("color: #CCCCCC; font-style: italic;")
        info_layout.addWidget(self.info_label)
        
        layout.addWidget(info_frame)
    
    def load_blocks(self):
        """Загружает список блоков."""
        try:
            with self.db.connect() as con:
                blocks = list(con.execute("SELECT id, block_no FROM blocks ORDER BY block_no"))
            
            self.block_combo.clear()
            for block in blocks:
                self.block_combo.addItem(f"{block['block_no']} (ID: {block['id']})", block['id'])
            
            if blocks:
                self.block_combo.setCurrentIndex(0)
                self.on_block_changed(self.block_combo.currentText())
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить блоки: {e}")
    
    def on_block_changed(self, text):
        """Обработчик изменения выбранного блока."""
        if not text:
            return
        
        try:
            block_id = self.block_combo.currentData()
            self.current_block_id = block_id
            self.refresh_data()
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при выборе блока: {e}")
    
    def on_date_changed(self, qdate):
        """Обработчик изменения даты."""
        self.current_date = qdate.toString("yyyy-MM-dd")
        self.refresh_data()
    
    def refresh_data(self):
        """Обновляет данные показаний."""
        if not self.current_block_id:
            return
        
        try:
            # Очищаем таблицу
            self.readings_table.setRowCount(0)
            
            # Получаем показания за выбранную дату
            readings = self.pipeline_service.get_acid_pipeline_readings(
                self.current_date, self.current_block_id
            )
            
            # Заполняем таблицу
            for i, reading in enumerate(readings):
                self.readings_table.insertRow(i)
                
                # ID
                self.readings_table.setItem(i, 0, QTableWidgetItem(str(reading.id)))
                
                # Название трубопровода
                pipeline_name = f"К-{reading.acid_pipeline_id}"  # TODO: получить реальное название
                self.readings_table.setItem(i, 1, QTableWidgetItem(pipeline_name))
                
                # Предыдущие показания
                prev_item = QTableWidgetItem(f"{reading.counter_prev_eff or 0:.2f}")
                prev_item.setData(Qt.ItemDataRole.UserRole, reading.counter_prev_eff)
                self.readings_table.setItem(i, 2, prev_item)
                
                # Текущие показания
                curr_item = QTableWidgetItem(f"{reading.counter_curr or 0:.2f}")
                curr_item.setData(Qt.ItemDataRole.UserRole, reading.counter_curr)
                self.readings_table.setItem(i, 3, curr_item)
                
                # Объём
                volume = reading.volume_m3 or 0.0
                volume_item = QTableWidgetItem(f"{volume:.2f}")
                volume_item.setData(Qt.ItemDataRole.UserRole, volume)
                self.readings_table.setItem(i, 4, volume_item)
                
                # Часы работы
                hours_item = QTableWidgetItem(f"{reading.hours or 0:.1f}")
                hours_item.setData(Qt.ItemDataRole.UserRole, reading.hours)
                self.readings_table.setItem(i, 5, hours_item)
                
                # Простой
                downtime_item = QTableWidgetItem(f"{reading.downtime_h or 0:.1f}")
                downtime_item.setData(Qt.ItemDataRole.UserRole, reading.downtime_h)
                self.readings_table.setItem(i, 6, downtime_item)
                
                # Статус (пока заглушка)
                status_item = QTableWidgetItem("Draft")
                status_item.setBackground(QColor("#FFA500"))  # Оранжевый для draft
                status_item.setForeground(QBrush(QColor("#1E1E1E")))
                self.readings_table.setItem(i, 7, status_item)
            
            # Обновляем информацию
            total_volume = sum(r.volume_m3 or 0.0 for r in readings)
            self.info_label.setText(
                f"Блок {self.current_block_id}, {self.current_date}: "
                f"{len(readings)} показаний, общий объём: {total_volume:.2f} м³"
            )
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить показания: {e}")
    
    def add_reading(self):
        """Добавляет новые показания."""
        if not self.current_block_id:
            QMessageBox.warning(self, "Предупреждение", "Выберите блок")
            return
        
        try:
            # Получаем конфигурацию трубопроводов
            config = self.pipeline_service.get_block_pipeline_config(self.current_block_id)
            
            if not config.acid_pipelines:
                QMessageBox.warning(self, "Предупреждение", "Нет кислотных трубопроводов")
                return
            
            # Выбираем трубопровод
            pipeline_names = [f"{p.name} (ID: {p.id})" for p in config.acid_pipelines]
            pipeline_name, ok = QInputDialog.getItem(
                self, "Выбор трубопровода",
                "Выберите кислотный трубопровод:",
                pipeline_names, 0, False
            )
            
            if ok and pipeline_name:
                pipeline_id = int(pipeline_name.split("(ID: ")[1].rstrip(")"))
                
                # Открываем диалог ввода
                from ..dialogs.acid_reading_dialog import AcidReadingDialog
                dialog = AcidReadingDialog(
                    self, pipeline_id, pipeline_name, self.current_date
                )
                
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    data = dialog.get_data()
                    
                    # Вставляем показания
                    reading_id = self.pipeline_service.insert_acid_pipeline_reading(
                        data['date'], pipeline_id,
                        data['prev_counter'], data['curr_counter'],
                        data['hours'], data['downtime'], data['note']
                    )
                    
                    QMessageBox.information(self, "Успех", "Показания добавлены")
                    self.refresh_data()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось добавить показания: {e}")
    
    def edit_reading(self):
        """Редактирует выбранные показания."""
        current_row = self.readings_table.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите строку для редактирования")
            return
        
        # TODO: Реализовать редактирование
        QMessageBox.information(self, "Информация", "Функция редактирования будет реализована позже")
    
    def delete_reading(self):
        """Удаляет выбранные показания."""
        current_row = self.readings_table.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите строку для удаления")
            return
        
        # TODO: Реализовать удаление
        QMessageBox.information(self, "Информация", "Функция удаления будет реализована позже")
    
    def validate_reading(self):
        """Валидирует выбранные показания."""
        current_row = self.readings_table.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите строку для валидации")
            return
        
        # TODO: Реализовать валидацию
        QMessageBox.information(self, "Информация", "Функция валидации будет реализована позже")
    
    def create_daily_summary(self):
        """Создаёт сводный отчёт за сутки."""
        if not self.current_block_id or not self.current_date:
            QMessageBox.warning(self, "Предупреждение", "Выберите блок и дату")
            return
        
        try:
            from core.services.daily_workflow import DailyWorkflowService
            workflow_service = DailyWorkflowService(self.db)
            
            # Создаём сводку
            summary_id = workflow_service.create_daily_summary(self.current_date, "dispatcher")
            
            # Обновляем расчёты
            success = workflow_service.update_daily_summary_calculations(self.current_date)
            
            if success:
                QMessageBox.information(self, "Успех", "Сводный отчёт создан и расчёты обновлены")
                self.refresh_data()
            else:
                QMessageBox.warning(self, "Предупреждение", "Отчёт создан, но ошибка в расчётах")
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось создать сводный отчёт: {e}")
    
    def approve_daily_summary(self):
        """Утверждает сводный отчёт за сутки."""
        if not self.current_date:
            QMessageBox.warning(self, "Предупреждение", "Выберите дату")
            return
        
        try:
            from core.services.daily_workflow import DailyWorkflowService
            workflow_service = DailyWorkflowService(self.db)
            
            # Запрашиваем комментарий технолога
            comment, ok = QInputDialog.getText(
                self, "Утверждение отчёта",
                "Комментарий технолога:",
                QLineEdit.EchoMode.Normal,
                ""
            )
            
            if ok:
                # Утверждаем отчёт
                success = workflow_service.approve_daily_summary(
                    self.current_date, "technologist", comment
                )
                
                if success:
                    QMessageBox.information(self, "Успех", "Отчёт утверждён технологом")
                    self.refresh_data()
                else:
                    QMessageBox.warning(self, "Предупреждение", "Не удалось утвердить отчёт. Проверьте, что все показания валидированы.")
                    
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось утвердить отчёт: {e}") 
