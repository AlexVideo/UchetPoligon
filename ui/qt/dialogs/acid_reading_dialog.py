from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QFormLayout, QDateEdit, QDoubleSpinBox, QLineEdit, QTextEdit,
    QFrame, QMessageBox, QDialogButtonBox, QProgressBar
)
from PyQt6.QtCore import Qt, QDate, QTimer
from PyQt6.QtGui import QFont, QColor, QPalette
import sys
from pathlib import Path

# Добавляем корневую папку в путь
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

class AcidReadingDialog(QDialog):
    """Улучшенный диалог ввода показаний счётчика кислоты."""
    
    def __init__(self, parent=None, acid_pipeline_id=None, pipeline_name="", date_str=""):
        super().__init__(parent)
        self.acid_pipeline_id = acid_pipeline_id
        self.pipeline_name = pipeline_name
        self.date_str = date_str
        self.setup_ui()
        self.setup_validation()
        
    def setup_ui(self):
        """Настройка интерфейса диалога."""
        self.setWindowTitle(f"🧪 Показания счётчика - {self.pipeline_name}")
        self.setFixedSize(500, 450)
        self.setModal(True)
        
        # Устанавливаем стили
        self.setStyleSheet("""
            QDialog {
                background-color: #1E1E1E;
                color: #FFFFFF;
            }
            QLabel {
                color: #FFFFFF;
            }
            QDateEdit, QDoubleSpinBox, QLineEdit, QTextEdit {
                background-color: #3F3F46;
                color: #FFFFFF;
                border: 1px solid #5A5A5A;
                border-radius: 4px;
                padding: 8px;
                font-size: 11px;
            }
            QDateEdit:focus, QDoubleSpinBox:focus, QLineEdit:focus, QTextEdit:focus {
                border: 2px solid #007ACC;
            }
            QPushButton {
                background-color: #007ACC;
                color: #FFFFFF;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #005A9E;
            }
            QPushButton:pressed {
                background-color: #004578;
            }
            QPushButton:disabled {
                background-color: #3F3F46;
                color: #6B6B6B;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        
        # Заголовок
        header_frame = QFrame()
        header_frame.setStyleSheet("""
            QFrame {
                background-color: #2D2D30;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        
        header_layout = QVBoxLayout(header_frame)
        
        title = QLabel(f"📊 Ввод показаний счётчика кислоты")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title.setStyleSheet("color: #FFFFFF; margin-bottom: 5px;")
        
        subtitle = QLabel(f"Трубопровод: {self.pipeline_name}")
        subtitle.setFont(QFont("Segoe UI", 11))
        subtitle.setStyleSheet("color: #CCCCCC;")
        
        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        layout.addWidget(header_frame)
        
        # Основная форма
        form_frame = QFrame()
        form_frame.setStyleSheet("""
            QFrame {
                background-color: #2D2D30;
                border: 1px solid #3F3F46;
                border-radius: 8px;
                padding: 20px;
            }
        """)
        
        form_layout = QFormLayout(form_frame)
        form_layout.setSpacing(15)
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        
        # Дата
        self.date_edit = QDateEdit()
        self.date_edit.setDate(QDate.fromString(self.date_str, "yyyy-MM-dd"))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setMinimumWidth(200)
        form_layout.addRow("📅 Дата:", self.date_edit)
        
        # Предыдущие показания
        self.prev_counter = QDoubleSpinBox()
        self.prev_counter.setRange(0, 999999.99)
        self.prev_counter.setDecimals(2)
        self.prev_counter.setSuffix(" м³")
        self.prev_counter.setMinimumWidth(200)
        self.prev_counter.setValue(0.0)
        form_layout.addRow("🔢 Предыдущие показания:", self.prev_counter)
        
        # Текущие показания
        self.curr_counter = QDoubleSpinBox()
        self.curr_counter.setRange(0, 999999.99)
        self.curr_counter.setDecimals(2)
        self.curr_counter.setSuffix(" м³")
        self.curr_counter.setMinimumWidth(200)
        self.curr_counter.setValue(0.0)
        form_layout.addRow("🔢 Текущие показания:", self.curr_counter)
        
        # Расчёт объёма
        self.volume_label = QLabel("0.00 м³")
        self.volume_label.setStyleSheet("""
            QLabel {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 4px;
                padding: 8px;
                color: #00FF00;
                font-weight: bold;
                font-size: 12px;
            }
        """)
        self.volume_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        form_layout.addRow("📈 Расчётный объём:", self.volume_label)
        
        # Часы работы
        self.hours = QDoubleSpinBox()
        self.hours.setRange(0, 24.0)
        self.hours.setDecimals(1)
        self.hours.setSuffix(" ч")
        self.hours.setValue(24.0)
        self.hours.setMinimumWidth(200)
        form_layout.addRow("⏰ Часы работы:", self.hours)
        
        # Часы простоя
        self.downtime = QDoubleSpinBox()
        self.downtime.setRange(0, 24.0)
        self.downtime.setDecimals(1)
        self.downtime.setSuffix(" ч")
        self.downtime.setMinimumWidth(200)
        form_layout.addRow("⏸️ Часы простоя:", self.downtime)
        
        # Примечание
        self.note_edit = QTextEdit()
        self.note_edit.setPlaceholderText("Введите примечание к показаниям...")
        self.note_edit.setMaximumHeight(80)
        self.note_edit.setMinimumWidth(300)
        form_layout.addRow("📝 Примечание:", self.note_edit)
        
        layout.addWidget(form_frame)
        
        # Панель валидации
        validation_frame = QFrame()
        validation_frame.setStyleSheet("""
            QFrame {
                background-color: #1E1E1E;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        
        validation_layout = QVBoxLayout(validation_frame)
        
        validation_title = QLabel("🔍 Валидация данных")
        validation_title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        validation_title.setStyleSheet("color: #FFA500;")
        
        self.validation_label = QLabel("Проверьте корректность введённых данных")
        self.validation_label.setStyleSheet("color: #CCCCCC; font-size: 10px;")
        
        validation_layout.addWidget(validation_title)
        validation_layout.addWidget(self.validation_label)
        
        layout.addWidget(validation_frame)
        
        # Кнопки
        button_frame = QFrame()
        button_frame.setStyleSheet("""
            QFrame {
                background-color: #252526;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 15px;
            }
        """)
        
        button_layout = QHBoxLayout(button_frame)
        button_layout.setSpacing(15)
        
        # Кнопка "Предварительный просмотр"
        preview_btn = QPushButton("👁️ Предварительный просмотр")
        preview_btn.clicked.connect(self.show_preview)
        
        # Кнопки диалога
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.validate_and_accept)
        button_box.rejected.connect(self.reject)
        
        # Применяем стили к кнопкам диалога
        for button in button_box.buttons():
            button.setStyleSheet("""
                QPushButton {
                    background-color: #007ACC;
                    color: #FFFFFF;
                    border: none;
                    padding: 10px 20px;
                    border-radius: 6px;
                    font-weight: bold;
                    font-size: 12px;
                    min-width: 100px;
                }
                QPushButton:hover {
                    background-color: #005A9E;
                }
                QPushButton:pressed {
                    background-color: #004578;
                }
            """)
        
        button_layout.addWidget(preview_btn)
        button_layout.addStretch()
        button_layout.addWidget(button_box)
        
        layout.addWidget(button_frame)
        
        # Подключаем валидацию
        self.curr_counter.valueChanged.connect(self.update_volume)
        self.prev_counter.valueChanged.connect(self.update_volume)
        self.hours.valueChanged.connect(self.validate_hours)
        self.downtime.valueChanged.connect(self.validate_hours)
    
    def setup_validation(self):
        """Настройка валидации."""
        self.validation_timer = QTimer()
        self.validation_timer.setSingleShot(True)
        self.validation_timer.timeout.connect(self.perform_validation)
        
        # Запускаем валидацию через 500мс после изменения
        self.curr_counter.valueChanged.connect(lambda: self.validation_timer.start(500))
        self.prev_counter.valueChanged.connect(lambda: self.validation_timer.start(500))
        self.hours.valueChanged.connect(lambda: self.validation_timer.start(500))
        self.downtime.valueChanged.connect(lambda: self.validation_timer.start(500))
    
    def update_volume(self):
        """Обновляет расчётный объём."""
        prev = self.prev_counter.value()
        curr = self.curr_counter.value()
        volume = max(0, curr - prev)
        
        self.volume_label.setText(f"{volume:.2f} м³")
        
        # Цветовая индикация
        if volume < 0:
            self.volume_label.setStyleSheet("""
                QLabel {
                    background-color: #FF6B6B;
                    border: 1px solid #FF6B6B;
                    border-radius: 4px;
                    padding: 8px;
                    color: #FFFFFF;
                    font-weight: bold;
                    font-size: 12px;
                }
            """)
        elif volume > 100:  # Большой объём
            self.volume_label.setStyleSheet("""
                QLabel {
                    background-color: #FFA500;
                    border: 1px solid #FFA500;
                    border-radius: 4px;
                    padding: 8px;
                    color: #FFFFFF;
                    font-weight: bold;
                    font-size: 12px;
                }
            """)
        else:  # Нормальный объём
            self.volume_label.setStyleSheet("""
                QLabel {
                    background-color: #00FF00;
                    border: 1px solid #00FF00;
                    border-radius: 4px;
                    padding: 8px;
                    color: #000000;
                    font-weight: bold;
                    font-size: 12px;
                }
            """)
    
    def validate_hours(self):
        """Валидация часов работы и простоя."""
        hours = self.hours.value()
        downtime = self.downtime.value()
        total = hours + downtime
        
        if total > 24.0:
            self.hours.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: #FF6B6B;
                    color: #FFFFFF;
                    border: 2px solid #FF6B6B;
                    border-radius: 4px;
                    padding: 8px;
                }
            """)
            self.downtime.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: #FF6B6B;
                    color: #FFFFFF;
                    border: 2px solid #FF6B6B;
                    border-radius: 4px;
                    padding: 8px;
                }
            """)
        else:
            self.hours.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: #3F3F46;
                    color: #FFFFFF;
                    border: 1px solid #5A5A5A;
                    border-radius: 4px;
                    padding: 8px;
                }
            """)
            self.downtime.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: #3F3F46;
                    color: #FFFFFF;
                    border: 1px solid #5A5A5A;
                    border-radius: 4px;
                    padding: 8px;
                }
            """)
    
    def perform_validation(self):
        """Выполняет валидацию данных."""
        errors = []
        warnings = []
        
        # Проверка показаний счётчика
        prev = self.prev_counter.value()
        curr = self.curr_counter.value()
        
        if curr < prev:
            errors.append("Текущие показания меньше предыдущих")
        elif curr == prev:
            warnings.append("Показания не изменились")
        elif curr - prev > 100:
            warnings.append("Большой объём за сутки")
        
        # Проверка часов
        hours = self.hours.value()
        downtime = self.downtime.value()
        
        if hours + downtime > 24.0:
            errors.append("Сумма часов работы и простоя превышает 24 часа")
        
        if hours == 0 and downtime == 0:
            warnings.append("Не указаны часы работы или простоя")
        
        # Обновляем сообщение валидации
        if errors:
            self.validation_label.setText(f"❌ Ошибки: {'; '.join(errors)}")
            self.validation_label.setStyleSheet("color: #FF6B6B; font-size: 10px;")
        elif warnings:
            self.validation_label.setText(f"⚠️ Предупреждения: {'; '.join(warnings)}")
            self.validation_label.setStyleSheet("color: #FFA500; font-size: 10px;")
        else:
            self.validation_label.setText("✅ Данные корректны")
            self.validation_label.setStyleSheet("color: #00FF00; font-size: 10px;")
    
    def show_preview(self):
        """Показывает предварительный просмотр данных."""
        data = self.get_data()
        
        preview_text = f"""
📊 ПРЕДВАРИТЕЛЬНЫЙ ПРОСМОТР

🏗️ Трубопровод: {self.pipeline_name}
📅 Дата: {data['date']}
🔢 Предыдущие показания: {data['prev_counter']:.2f} м³
🔢 Текущие показания: {data['curr_counter']:.2f} м³
📈 Расчётный объём: {data['curr_counter'] - data['prev_counter']:.2f} м³
⏰ Часы работы: {data['hours']:.1f} ч
⏸️ Часы простоя: {data['downtime']:.1f} ч
📝 Примечание: {data['note'] or 'Не указано'}

⚠️ Проверьте корректность данных перед сохранением!
        """.strip()
        
        QMessageBox.information(self, "Предварительный просмотр", preview_text)
    
    def validate_and_accept(self):
        """Валидирует данные и принимает диалог."""
        # Выполняем финальную валидацию
        self.perform_validation()
        
        # Проверяем критические ошибки
        prev = self.prev_counter.value()
        curr = self.curr_counter.value()
        hours = self.hours.value()
        downtime = self.downtime.value()
        
        if curr < prev:
            QMessageBox.critical(self, "Ошибка валидации", 
                               "Текущие показания не могут быть меньше предыдущих!")
            return
        
        if hours + downtime > 24.0:
            QMessageBox.critical(self, "Ошибка валидации", 
                               "Сумма часов работы и простоя не может превышать 24 часа!")
            return
        
        # Если всё хорошо, принимаем диалог
        self.accept()
    
    def get_data(self):
        """Возвращает данные диалога."""
        return {
            'date': self.date_edit.date().toString("yyyy-MM-dd"),
            'prev_counter': self.prev_counter.value(),
            'curr_counter': self.curr_counter.value(),
            'hours': self.hours.value(),
            'downtime': self.downtime.value(),
            'note': self.note_edit.toPlainText()
        } 